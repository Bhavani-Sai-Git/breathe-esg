"""
parsers/utility.py — Utility portal CSV export parser

What we're handling:
Enterprise clients download electricity consumption data from their utility
provider's web portal (BESCOM, TATA Power, Adani Electricity, etc.).
Each utility has a slightly different export format, but the core fields
are consistent: account/meter, billing period, consumption, demand.

Key challenges:
1. Billing periods don't align with calendar months (a bill might run Feb 3 – Mar 4)
2. Units vary: "Units", "kWh", "MWh" — "Units" is colloquial for kWh in India
3. Same meter might appear across multiple uploads (overlapping detection needed)
4. Some portals export multiple meters in one file; some export one per file

Design choice: We handle the most common Indian utility portal export shape.
If a client's portal looks different, the column alias table catches most variants.
"""

import csv
import io
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Iterator


COLUMN_ALIASES = {
    'account_number':    ['Account Number', 'Account No', 'Account No.', 'CA Number', 'Consumer No'],
    'meter_id':          ['Meter ID', 'Meter No', 'Meter Number', 'Meter Serial', 'Meter No.'],
    'period_start':      ['Billing Period Start', 'From Date', 'Bill From', 'Period Start', 'Start Date', 'Reading Date From'],
    'period_end':        ['Billing Period End', 'To Date', 'Bill To', 'Period End', 'End Date', 'Reading Date To'],
    'consumption':       ['Consumption (kWh)', 'Units Consumed', 'kWh', 'Energy (kWh)', 'Net Units', 'Consumption', 'Units'],
    'consumption_unit':  ['Unit', 'UoM', 'Consumption Unit'],
    'peak_demand':       ['Peak Demand (kVA)', 'Maximum Demand', 'MD (kVA)', 'Peak Demand', 'kVA'],
    'amount':            ['Amount', 'Bill Amount', 'Total Amount', 'Charges'],
    'currency':          ['Currency', 'Curr.'],
    'tariff_category':   ['Tariff Category', 'Tariff', 'Category', 'Consumer Category', 'Tariff Type'],
    'facility':          ['Facility', 'Location', 'Site', 'Building', 'Premise'],
}


def _build_alias_map(headers: list) -> dict:
    alias_to_canonical = {}
    for canonical, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            alias_to_canonical[alias.lower().strip()] = canonical
    result = {}
    for h in headers:
        canonical = alias_to_canonical.get(h.lower().strip())
        if canonical:
            result[h] = canonical
    return result


def _parse_date(date_str: str):
    """Utility portals use various date formats. Try common ones."""
    if not date_str or not date_str.strip():
        return None
    date_str = date_str.strip()
    formats = [
        '%d/%m/%Y', '%m/%d/%Y', '%Y-%m-%d',
        '%d-%m-%Y', '%d.%m.%Y', '%Y/%m/%d',
        '%d %b %Y', '%d-%b-%Y', '%d %B %Y',
    ]
    for fmt in formats:
        try:
            return datetime.strptime(date_str, fmt).date()
        except ValueError:
            continue
    return None


def _parse_decimal(val_str: str):
    if not val_str or not val_str.strip():
        return None
    s = val_str.strip().replace(',', '').replace(' ', '')
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def _normalize_consumption_unit(raw_unit: str) -> tuple:
    """
    Returns (normalized_unit, conversion_factor_to_kwh).
    "Units" is the common Indian colloquial term for kWh.
    """
    if not raw_unit:
        return 'kWh', 1.0

    u = raw_unit.strip().lower()
    mapping = {
        'kwh': ('kWh', 1.0),
        'kw h': ('kWh', 1.0),
        'units': ('kWh', 1.0),     # Indian colloquial
        'unit': ('kWh', 1.0),
        'mwh': ('kWh', 1000.0),
        'gwh': ('kWh', 1_000_000.0),
    }
    return mapping.get(u, ('unknown', None))


def parse_utility_csv(file_bytes: bytes) -> Iterator[dict]:
    """
    Yields one dict per billing record.
    A single file may contain multiple meters and multiple billing periods.
    """
    for encoding in ('utf-8-sig', 'cp1252', 'latin-1'):
        try:
            text = file_bytes.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        yield {'_parse_error': 'Could not decode file'}
        return

    lines = text.splitlines()
    # Skip any preamble lines (some portals put report title at top)
    data_start = 0
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped and ',' in stripped and len(stripped.split(',')) >= 3:
            data_start = i
            break

    reader = csv.DictReader(io.StringIO('\n'.join(lines[data_start:])))

    if not reader.fieldnames:
        yield {'_parse_error': 'No headers found'}
        return

    alias_map = _build_alias_map(reader.fieldnames)

    for row_num, row in enumerate(reader, start=2):
        try:
            canonical = {}
            for h, v in row.items():
                if h in alias_map:
                    canonical[alias_map[h]] = v.strip() if v else ''

            if not any(canonical.values()):
                continue

            consumption_raw = canonical.get('consumption', '')
            consumption = _parse_decimal(consumption_raw)

            # Unit: prefer explicit unit column, else infer from consumption column header
            raw_unit = canonical.get('consumption_unit', '')
            if not raw_unit:
                # Try to extract from the consumption column header itself
                # e.g. "Consumption (kWh)" → "kWh"
                for h in row.keys():
                    if 'kwh' in h.lower():
                        raw_unit = 'kWh'
                        break
                    elif 'unit' in h.lower() and alias_map.get(h) == 'consumption':
                        raw_unit = 'Units'
                        break

            normalized_unit, conversion = _normalize_consumption_unit(raw_unit)

            period_start = _parse_date(canonical.get('period_start', ''))
            period_end = _parse_date(canonical.get('period_end', ''))

            yield {
                'account_number': canonical.get('account_number', ''),
                'meter_id': canonical.get('meter_id', ''),
                'period_start': period_start,
                'period_start_raw': canonical.get('period_start', ''),
                'period_end': period_end,
                'period_end_raw': canonical.get('period_end', ''),
                'consumption': consumption,
                'consumption_unit_raw': raw_unit,
                'consumption_unit_normalized': normalized_unit,
                'conversion_to_kwh': conversion,
                'peak_demand_kva': _parse_decimal(canonical.get('peak_demand', '')),
                'amount': _parse_decimal(canonical.get('amount', '')),
                'currency': canonical.get('currency', 'INR'),
                'tariff_category': canonical.get('tariff_category', ''),
                'facility': canonical.get('facility', ''),
                '_row_number': row_num,
                '_parse_error': None,
            }

        except Exception as e:
            yield {'_row_number': row_num, '_parse_error': str(e), '_raw': dict(row)}
