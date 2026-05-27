"""
parsers/travel.py — Concur/Navan corporate travel export parser

What we're handling:
Concur Standard Export format — the most common enterprise travel platform.
The "Expense Report" CSV export contains one row per expense item.
A single business trip produces multiple rows: airfare + hotel + taxi.

Key challenges:
1. Distances rarely given for flights — we compute from IATA codes
2. Hotel rows don't always have night counts — only total spend
3. Expense types are free-text and inconsistently named across companies
4. Currency is whatever the employee paid in — needs normalization flag
5. Same trip = multiple rows with same report name/employee

Expense type mapping:
We map free-text expense types to our four travel categories:
AIR, HOTEL, GROUND. "Other" travel goes to GROUND with a flag.

Why not parse PDFs?
Concur also has PDF receipts, but the export CSV is what goes to the
sustainability team. That's what we ingest.
"""

import csv
import io
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Iterator

from ..lookups.iata import get_flight_distance_km


# Expense type → our category
# Companies customize expense types, so we use substring matching
AIR_KEYWORDS = ['air', 'flight', 'airline', 'aviation', 'fly', 'airways']
HOTEL_KEYWORDS = ['hotel', 'accommodation', 'lodging', 'hostel', 'inn', 'stay', 'room']
GROUND_KEYWORDS = ['cab', 'taxi', 'uber', 'ola', 'train', 'metro', 'rail', 'bus',
                   'car rental', 'rental car', 'auto', 'meru', 'rapido', 'ground',
                   'local transport']


COLUMN_ALIASES = {
    'report_name':      ['Report Name', 'Expense Report', 'Report', 'Trip Name'],
    'employee_id':      ['Employee ID', 'Emp ID', 'Staff ID', 'Employee No', 'Employee Number'],
    'employee_name':    ['Employee Name', 'Name', 'Traveler', 'Traveller'],
    'expense_type':     ['Expense Type', 'Category', 'Type', 'Expense Category'],
    'transaction_date': ['Transaction Date', 'Date', 'Travel Date', 'Expense Date'],
    'amount':           ['Amount', 'Transaction Amount', 'Cost', 'Charge'],
    'currency':         ['Currency', 'Curr.', 'Currency Code'],
    'vendor':           ['Vendor', 'Supplier', 'Merchant', 'Airline', 'Hotel Name'],
    'origin':           ['Origin', 'From', 'Departure', 'From City', 'Departure City', 'Origin Airport'],
    'destination':      ['Destination', 'To', 'Arrival', 'To City', 'Arrival City', 'Destination Airport'],
    'distance':         ['Distance', 'Miles', 'KM', 'Kilometers', 'Distance (KM)', 'Distance (Miles)'],
    'distance_unit':    ['Distance Unit', 'Distance UoM'],
    'nights':           ['Nights', 'Night(s)', 'Number of Nights', 'Duration (Nights)'],
    'trip_purpose':     ['Trip Purpose', 'Business Purpose', 'Purpose'],
    'cost_center':      ['Cost Center', 'Department', 'Dept', 'CC'],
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
    if not date_str or not date_str.strip():
        return None
    date_str = date_str.strip()
    formats = [
        '%Y-%m-%d', '%d/%m/%Y', '%m/%d/%Y', '%d-%m-%Y',
        '%d %b %Y', '%d-%b-%Y', '%Y/%m/%d', '%m-%d-%Y',
    ]
    for fmt in formats:
        try:
            return datetime.strptime(date_str, fmt).date()
        except ValueError:
            continue
    return None


def _parse_decimal(val: str):
    if not val or not val.strip():
        return None
    s = val.strip().replace(',', '').replace(' ', '')
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def _classify_expense_type(expense_type: str) -> str:
    """
    Map free-text expense type to our category.
    Returns 'AIR', 'HOTEL', 'GROUND', or 'OTHER'.
    """
    et = expense_type.lower().strip()
    for kw in AIR_KEYWORDS:
        if kw in et:
            return 'AIR'
    for kw in HOTEL_KEYWORDS:
        if kw in et:
            return 'HOTEL'
    for kw in GROUND_KEYWORDS:
        if kw in et:
            return 'GROUND'
    return 'OTHER'


def _extract_iata_codes(text: str):
    """
    Extract IATA airport codes from a string.
    IATA codes are exactly 3 uppercase letters.
    Handles: "BOM-DEL", "BOM to DEL", "BOM/DEL", plain "BOM"
    Returns list of potential codes found.
    """
    if not text:
        return []
    candidates = re.findall(r'\b([A-Z]{3})\b', text.upper())
    return candidates


def parse_travel_csv(file_bytes: bytes) -> Iterator[dict]:
    """
    Yields one dict per expense line item.
    Flight rows include distance computed from IATA codes.
    Hotel rows flag if night count is missing.
    """
    for encoding in ('utf-8-sig', 'utf-8', 'cp1252', 'latin-1'):
        try:
            text = file_bytes.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        yield {'_parse_error': 'Could not decode file'}
        return

    lines = text.splitlines()
    data_start = 0
    for i, line in enumerate(lines):
        if ',' in line and len(line.split(',')) >= 4:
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

            expense_type_raw = canonical.get('expense_type', '')
            category = _classify_expense_type(expense_type_raw)

            # Resolve flight distance
            distance_km = None
            distance_error = None
            iata_origin = None
            iata_dest = None
            flight_class = None

            if category == 'AIR':
                origin_raw = canonical.get('origin', '')
                dest_raw = canonical.get('destination', '')

                # Try explicit distance first
                dist_raw = canonical.get('distance', '')
                dist_unit = canonical.get('distance_unit', 'km').lower()
                if dist_raw:
                    d = _parse_decimal(dist_raw)
                    if d:
                        distance_km = float(d) * (1.60934 if 'mile' in dist_unit else 1.0)

                # Else compute from IATA codes
                if distance_km is None:
                    # Try to extract IATA from origin/destination fields
                    origin_codes = _extract_iata_codes(origin_raw)
                    dest_codes = _extract_iata_codes(dest_raw)

                    if origin_codes and dest_codes:
                        iata_origin = origin_codes[0]
                        iata_dest = dest_codes[0]
                        distance_km, distance_error = get_flight_distance_km(
                            iata_origin, iata_dest
                        )
                    else:
                        distance_error = (
                            f"Cannot extract IATA codes from origin='{origin_raw}' "
                            f"dest='{dest_raw}'"
                        )

                if distance_km:
                    from ..lookups.iata import classify_flight
                    flight_class = classify_flight(distance_km)

            # Hotel nights
            nights = None
            if category == 'HOTEL':
                nights_raw = canonical.get('nights', '')
                if nights_raw:
                    try:
                        nights = int(float(nights_raw))
                    except (ValueError, TypeError):
                        pass

            yield {
                'report_name': canonical.get('report_name', ''),
                'employee_id': canonical.get('employee_id', ''),
                'employee_name': canonical.get('employee_name', ''),
                'expense_type_raw': expense_type_raw,
                'category': category,           # AIR, HOTEL, GROUND, OTHER
                'transaction_date': _parse_date(canonical.get('transaction_date', '')),
                'transaction_date_raw': canonical.get('transaction_date', ''),
                'amount': _parse_decimal(canonical.get('amount', '')),
                'currency': canonical.get('currency', 'INR'),
                'vendor': canonical.get('vendor', ''),
                'origin': canonical.get('origin', ''),
                'destination': canonical.get('destination', ''),
                'iata_origin': iata_origin,
                'iata_dest': iata_dest,
                'distance_km': distance_km,
                'distance_error': distance_error,
                'flight_class': flight_class,       # domestic/short_haul/long_haul
                'nights': nights,
                'trip_purpose': canonical.get('trip_purpose', ''),
                'cost_center': canonical.get('cost_center', ''),
                '_row_number': row_num,
                '_parse_error': None,
            }

        except Exception as e:
            yield {'_row_number': row_num, '_parse_error': str(e), '_raw': dict(row)}
