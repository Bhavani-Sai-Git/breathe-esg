"""
parsers/sap.py — SAP ALV flat file (MB51-style) parser

What we're handling:
SAP MB51 is the Material Documents report. When a plant issues fuel to production
or receives goods from a vendor, it creates a material document. The ALV grid export
gives you these documents as CSV or XLSX (we handle CSV).

Column header normalization:
SAP GUI can export in any language depending on system locale.
We maintain a mapping of known German and English header variants.
Unknown headers get skipped with a note — we don't fail the whole file.

Date formats:
SAP German locale: DD.MM.YYYY
SAP English locale: MM/DD/YYYY or YYYY-MM-DD
We try all three formats; first match wins.

Encoding:
SAP exports are often Windows-1252 (CP1252), not UTF-8.
We try UTF-8 first, fall back to CP1252.
"""

import csv
import io
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Iterator


# Canonical column name → list of header aliases (EN + DE)
COLUMN_ALIASES = {
    'posting_date':    ['Posting Date', 'Buchungsdatum', 'Pstng Date', 'Belegdatum'],
    'material_doc':    ['Material Doc.', 'Materialbelegpos.', 'Material Document', 'Beleg'],
    'material':        ['Material', 'Material (short text)', 'Matnr'],
    'material_desc':   ['Material Description', 'Materialkurztext', 'Short Text', 'Bezeichnung'],
    'plant':           ['Plant', 'Werk'],
    'movement_type':   ['Movement Type', 'Bewegungsart', 'Mvt Type', 'BewArt'],
    'quantity':        ['Quantity', 'Menge', 'Qty'],
    'uom':             ['Unit of Entry', 'Base Unit of Measure', 'BUn', 'ME', 'UoM', 'Einheit'],
    'amount':          ['Amount in LC', 'Betrag in HW', 'Amount', 'Betrag', 'Val. in loc.cur.'],
    'currency':        ['Currency', 'Währung', 'Curr.'],
    'vendor':          ['Vendor', 'Lieferant', 'Vendor/Customer'],
    'text':            ['Text', 'Header Text', 'Kopftext', 'Item Text'],
}


def _build_alias_map(headers: list) -> dict:
    """Map actual CSV headers to our canonical column names."""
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
    """Try multiple SAP date formats. Returns datetime.date or None."""
    if not date_str or not date_str.strip():
        return None
    date_str = date_str.strip()
    formats = ['%d.%m.%Y', '%m/%d/%Y', '%Y-%m-%d', '%d/%m/%Y']
    for fmt in formats:
        try:
            return datetime.strptime(date_str, fmt).date()
        except ValueError:
            continue
    return None


def _parse_quantity(qty_str: str):
    """
    SAP quantity fields use locale-specific decimal separators.
    German: 1.000,50 (period=thousands, comma=decimal)
    English: 1,000.50 (comma=thousands, period=decimal)
    """
    if not qty_str or not qty_str.strip():
        return None
    s = qty_str.strip().replace(' ', '')

    # Detect German format: has comma after period (1.234,56)
    if ',' in s and '.' in s:
        if s.rfind(',') > s.rfind('.'):
            # German: remove periods (thousands), replace comma with period
            s = s.replace('.', '').replace(',', '.')
        else:
            # English: remove commas (thousands)
            s = s.replace(',', '')
    elif ',' in s and '.' not in s:
        # Could be German decimal (1234,56) or English thousands (1,234)
        # Heuristic: if comma splits into exactly 3 digits on right → thousands
        parts = s.split(',')
        if len(parts) == 2 and len(parts[1]) == 3:
            s = s.replace(',', '')
        else:
            s = s.replace(',', '.')

    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def parse_sap_csv(file_bytes: bytes) -> Iterator[dict]:
    """
    Yields one dict per data row with canonical field names.
    Each dict has a '_parse_error' key if the row couldn't be parsed.
    Never raises — errors are embedded in the row dict.

    Why iterate instead of returning list?
    Memory efficiency. We process and save each row as we go.
    A 50k-row SAP export shouldn't require 50k dicts in memory at once.
    """
    # Try UTF-8 first, fall back to Windows-1252 (common SAP export encoding)
    for encoding in ('utf-8-sig', 'cp1252', 'latin-1'):
        try:
            text = file_bytes.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        yield {'_parse_error': 'Could not decode file — tried UTF-8, CP1252, Latin-1'}
        return

    # SAP exports sometimes have header lines before the actual column row
    # We skip lines that don't look like data (short lines, SAP report titles)
    lines = text.splitlines()
    data_start = 0
    for i, line in enumerate(lines):
        if ',' in line and len(line.split(',')) >= 4:
            data_start = i
            break

    reader = csv.DictReader(io.StringIO('\n'.join(lines[data_start:])))

    if not reader.fieldnames:
        yield {'_parse_error': 'No headers found in file'}
        return

    alias_map = _build_alias_map(reader.fieldnames)

    if 'quantity' not in alias_map.values():
        yield {
            '_parse_error': (
                f"Required column 'Quantity/Menge' not found. "
                f"Found headers: {list(reader.fieldnames)}"
            )
        }
        return

    for row_num, row in enumerate(reader, start=2):
        try:
            # Remap to canonical names
            canonical = {}
            for original_key, value in row.items():
                if original_key in alias_map:
                    canonical[alias_map[original_key]] = value.strip() if value else ''

            # Skip completely empty rows (SAP exports often have trailing blank rows)
            if not any(canonical.values()):
                continue

            quantity = _parse_quantity(canonical.get('quantity', ''))
            posting_date = _parse_date(canonical.get('posting_date', ''))

            result = {
                'posting_date': posting_date,
                'posting_date_raw': canonical.get('posting_date', ''),
                'material_doc': canonical.get('material_doc', ''),
                'material': canonical.get('material', ''),
                'material_desc': canonical.get('material_desc', ''),
                'plant': canonical.get('plant', ''),
                'movement_type': canonical.get('movement_type', '').strip(),
                'quantity': quantity,
                'uom': canonical.get('uom', '').upper().strip(),
                'amount': _parse_quantity(canonical.get('amount', '')),
                'currency': canonical.get('currency', ''),
                'vendor': canonical.get('vendor', ''),
                'text': canonical.get('text', ''),
                '_row_number': row_num,
                '_parse_error': None,
            }

            # Flag parse-level issues (not validation — that's the flag engine)
            if quantity is None:
                result['_parse_error'] = f"Could not parse quantity: '{canonical.get('quantity')}'"
            if posting_date is None and canonical.get('posting_date'):
                result['_parse_error'] = (
                    result.get('_parse_error') or ''
                ) + f" Could not parse date: '{canonical.get('posting_date')}'"

            yield result

        except Exception as e:
            yield {'_row_number': row_num, '_parse_error': str(e), '_raw': dict(row)}
