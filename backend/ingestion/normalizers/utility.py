"""
normalizers/utility.py — Transform parsed utility rows into ActivityRecord data

Electricity = always Scope 2 (purchased electricity, market-based or location-based).
No classification ambiguity here.

Main normalization task: convert all consumption to kWh.
Secondary task: flag overlapping periods (same meter, dates overlap).
"""

from decimal import Decimal


def normalize_utility_row(parsed_row: dict) -> dict:
    """
    Returns normalized ActivityRecord fields for a utility billing row.
    """
    warnings = []

    # --- Unit normalization ---
    consumption = parsed_row.get('consumption')
    conversion = parsed_row.get('conversion_to_kwh')
    unit_normalized = parsed_row.get('consumption_unit_normalized', 'kWh')

    if consumption is not None and conversion is not None:
        normalized_value = Decimal(str(consumption)) * Decimal(str(conversion))
        normalized_unit = 'kWh'
    else:
        normalized_value = consumption
        normalized_unit = unit_normalized

    if unit_normalized == 'unknown':
        warnings.append(
            f"Unit '{parsed_row.get('consumption_unit_raw')}' not recognized — "
            "consumption stored as-is, assumed kWh"
        )

    # --- Period ---
    period_start = parsed_row.get('period_start')
    period_end = parsed_row.get('period_end')

    if not period_start and parsed_row.get('period_start_raw'):
        warnings.append(f"Could not parse period start: '{parsed_row.get('period_start_raw')}'")
    if not period_end and parsed_row.get('period_end_raw'):
        warnings.append(f"Could not parse period end: '{parsed_row.get('period_end_raw')}'")

    # --- Source identifiers ---
    # meter_id is the most stable identifier for a facility's electricity account
    source_entity = parsed_row.get('meter_id') or parsed_row.get('account_number', '')
    source_reference = parsed_row.get('account_number', '')

    description_parts = []
    if parsed_row.get('facility'):
        description_parts.append(f"Facility: {parsed_row['facility']}")
    if parsed_row.get('tariff_category'):
        description_parts.append(f"Tariff: {parsed_row['tariff_category']}")
    if parsed_row.get('peak_demand_kva'):
        description_parts.append(f"Peak demand: {parsed_row['peak_demand_kva']} kVA")
    description = ' | '.join(description_parts)

    return {
        'skip': False,
        'scope': 2,
        'category': 'ELECTRICITY',
        'activity_value': consumption or Decimal('0'),
        'activity_unit': parsed_row.get('consumption_unit_raw') or 'kWh',
        'normalized_value': normalized_value,
        'normalized_unit': normalized_unit,
        'period_start': period_start,
        'period_end': period_end,
        'source_entity': source_entity,
        'source_reference': source_reference,
        'description': description,
        'normalization_warnings': warnings,
        # metadata for overlap detection in flag engine
        '_meter_id': source_entity,
        '_unit_raw': parsed_row.get('consumption_unit_raw'),
        '_unit_normalized': unit_normalized,
    }
