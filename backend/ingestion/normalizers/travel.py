"""
normalizers/travel.py — Transform parsed travel rows into ActivityRecord data

Scope classification:
- All business travel is Scope 3, Category 6 (GHG Protocol)
- Subcategory: AIR, HOTEL, GROUND

Activity unit by category:
- AIR: km (great-circle distance, one-way). Emission factors are per passenger-km.
- HOTEL: nights
- GROUND: km if available, else amount (flagged)

Currency: we store the original currency and flag non-INR for attention.
We don't do FX conversion — that's a finance system concern, not ESG.
"""

from decimal import Decimal


CATEGORY_MAP = {
    'AIR': 'BUSINESS_TRAVEL_AIR',
    'HOTEL': 'BUSINESS_TRAVEL_HOTEL',
    'GROUND': 'BUSINESS_TRAVEL_GROUND',
    'OTHER': 'BUSINESS_TRAVEL_GROUND',  # best-guess fallback
}


def normalize_travel_row(parsed_row: dict) -> dict:
    """
    Returns normalized ActivityRecord fields for a travel expense row.
    """
    warnings = []
    category_raw = parsed_row.get('category', 'OTHER')
    category = CATEGORY_MAP.get(category_raw, 'BUSINESS_TRAVEL_GROUND')

    # --- Activity value and unit by category ---
    if category == 'BUSINESS_TRAVEL_AIR':
        distance_km = parsed_row.get('distance_km')
        if distance_km is not None:
            activity_value = Decimal(str(round(distance_km, 2)))
            activity_unit = 'km'
            normalized_value = activity_value
            normalized_unit = 'km'
        else:
            # No distance — store amount as proxy, flag it
            activity_value = parsed_row.get('amount') or Decimal('0')
            activity_unit = parsed_row.get('currency', 'INR')
            normalized_value = None
            normalized_unit = None
            warnings.append(
                parsed_row.get('distance_error') or
                "Flight distance could not be computed — no IATA codes found"
            )

    elif category == 'BUSINESS_TRAVEL_HOTEL':
        nights = parsed_row.get('nights')
        if nights is not None and nights > 0:
            activity_value = Decimal(str(nights))
            activity_unit = 'nights'
            normalized_value = activity_value
            normalized_unit = 'nights'
        else:
            # No night count — store amount, flag
            activity_value = parsed_row.get('amount') or Decimal('0')
            activity_unit = parsed_row.get('currency', 'INR')
            normalized_value = None
            normalized_unit = None
            warnings.append("Hotel expense but number of nights not found — cannot compute emission")

    else:  # GROUND
        distance_km = parsed_row.get('distance_km')
        if distance_km is not None:
            activity_value = Decimal(str(round(distance_km, 2)))
            activity_unit = 'km'
            normalized_value = activity_value
            normalized_unit = 'km'
        else:
            activity_value = parsed_row.get('amount') or Decimal('0')
            activity_unit = parsed_row.get('currency', 'INR')
            normalized_value = None
            normalized_unit = None
            warnings.append("Ground transport: no distance data — amount stored as proxy")

    if category_raw == 'OTHER':
        warnings.append(
            f"Expense type '{parsed_row.get('expense_type_raw')}' not classified — "
            "treated as ground transport"
        )

    # Currency flag
    currency = parsed_row.get('currency', 'INR')
    if currency and currency.upper() not in ('INR', 'INR '):
        warnings.append(f"Non-INR expense ({currency}) — FX conversion not applied")

    # Source identifiers
    source_entity = parsed_row.get('employee_id', '')
    source_reference = parsed_row.get('report_name', '')

    desc_parts = []
    if parsed_row.get('employee_name'):
        desc_parts.append(f"Employee: {parsed_row['employee_name']}")
    if parsed_row.get('vendor'):
        desc_parts.append(f"Vendor: {parsed_row['vendor']}")
    if parsed_row.get('origin') or parsed_row.get('destination'):
        desc_parts.append(f"Route: {parsed_row.get('origin', '')} → {parsed_row.get('destination', '')}")
    if parsed_row.get('flight_class'):
        desc_parts.append(f"Flight class: {parsed_row['flight_class']}")
    if parsed_row.get('trip_purpose'):
        desc_parts.append(f"Purpose: {parsed_row['trip_purpose']}")

    return {
        'skip': False,
        'scope': 3,
        'category': category,
        'activity_value': activity_value,
        'activity_unit': activity_unit,
        'normalized_value': normalized_value,
        'normalized_unit': normalized_unit,
        'period_start': parsed_row.get('transaction_date'),
        'period_end': parsed_row.get('transaction_date'),
        'source_entity': source_entity,
        'source_reference': source_reference,
        'description': ' | '.join(desc_parts),
        'normalization_warnings': warnings,
        # metadata for flag engine
        '_category_raw': category_raw,
        '_has_distance': parsed_row.get('distance_km') is not None,
        '_has_nights': parsed_row.get('nights') is not None,
        '_currency': currency,
    }
