"""
normalizers/sap.py — Transform parsed SAP rows into ActivityRecord data

The normalizer sits between the parser (which handles file format)
and the model (which stores canonical data). Its job:

1. Classify: what scope/category is this row?
2. Convert units: SAP UoM → our normalized unit
3. Filter: skip rows that are receipts (not consumption)
4. Build: return a dict ready to create an ActivityRecord

Why filter receipts here and not in the flag engine?
Movement type 101 (goods receipt) is inbound stock, categorically different
from consumption. Including it would double-count emissions. This is a
normalization decision, not a quality flag.
"""

from decimal import Decimal
from ..lookups.uom import (
    SAP_UOM_MAP, CONSUMPTION_MOVEMENT_TYPES,
    RECEIPT_MOVEMENT_TYPES, classify_sap_material
)


def normalize_sap_row(parsed_row: dict) -> dict:
    """
    Takes output of parse_sap_csv() and returns a dict with:
    - All fields needed to create an ActivityRecord
    - A 'skip' key if this row should not create a record (e.g., receipt)
    - A 'normalization_warnings' list of non-blocking issues
    """
    warnings = []
    skip_reason = None

    # --- Movement type classification ---
    mvt = parsed_row.get('movement_type', '').strip()

    if mvt in RECEIPT_MOVEMENT_TYPES:
        # Goods receipt is inbound stock, not consumption. Skip.
        # We still save the RawRecord, but don't create an ActivityRecord.
        return {
            'skip': True,
            'skip_reason': f"Movement type {mvt} is goods receipt (inbound stock), not consumption",
        }

    if mvt and mvt not in CONSUMPTION_MOVEMENT_TYPES:
        warnings.append(f"Movement type '{mvt}' not in known consumption types — treating as consumption")

    # --- Unit normalization ---
    uom_raw = parsed_row.get('uom', '').upper().strip()
    uom_mapping = SAP_UOM_MAP.get(uom_raw)

    if uom_mapping:
        activity_unit, conversion_factor = uom_mapping
        quantity = parsed_row.get('quantity')
        if quantity is not None and conversion_factor:
            normalized_value = Decimal(str(quantity)) * Decimal(str(conversion_factor))
            normalized_unit = activity_unit
        else:
            normalized_value = quantity
            normalized_unit = activity_unit
    else:
        activity_unit = 'unknown'
        normalized_value = parsed_row.get('quantity')
        normalized_unit = 'unknown'
        warnings.append(f"SAP UoM '{uom_raw}' not in mapping table — unit stored as-is")

    # --- Scope and category ---
    material_desc = parsed_row.get('material_desc', '') or parsed_row.get('text', '')
    category = classify_sap_material(material_desc)

    if category == 'FUEL_COMBUSTION':
        scope = 1
    else:
        # Purchased goods = Scope 3 Category 1
        scope = 3

    # --- Period ---
    posting_date = parsed_row.get('posting_date')
    # SAP material documents are point-in-time. period_start = period_end = posting date.
    # In real use, you'd aggregate by month. For per-document ingestion, we use the doc date.

    # --- Source identifiers ---
    source_entity = parsed_row.get('plant', '')
    source_reference = parsed_row.get('material_doc', '')
    description = (
        f"{parsed_row.get('material_desc', '')} | "
        f"Material: {parsed_row.get('material', '')} | "
        f"Vendor: {parsed_row.get('vendor', '')} | "
        f"Text: {parsed_row.get('text', '')}"
    ).strip(' |')

    return {
        'skip': False,
        'scope': scope,
        'category': category,
        'activity_value': parsed_row.get('quantity') or Decimal('0'),
        'activity_unit': activity_unit,
        'normalized_value': normalized_value,
        'normalized_unit': normalized_unit,
        'period_start': posting_date,
        'period_end': posting_date,
        'source_entity': source_entity,
        'source_reference': source_reference,
        'description': description,
        'normalization_warnings': warnings,
        # metadata for flag engine
        '_movement_type': mvt,
        '_uom_raw': uom_raw,
        '_uom_known': uom_mapping is not None,
    }
