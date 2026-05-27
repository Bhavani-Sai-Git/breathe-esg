"""
pipeline.py — Orchestrates the parse → normalize → flag → persist pipeline

This is called from the API views. It's synchronous — the HTTP request
blocks until processing is done. This is a deliberate tradeoff documented
in TRADEOFFS.md. At scale (>10k rows), this moves to Celery.

Transaction handling:
Each row is processed inside the outer transaction. If the database transaction
rolls back, all rows from that batch are rolled back. This is correct —
partial batches are worse than failed batches.

Why not use bulk_create?
bulk_create skips signals and doesn't return PKs on some databases before
Django 4.1. We need PKs to create FK relationships (RawRecord → ActivityRecord → Flags).
Row counts are small enough that individual saves are fine.
"""

from django.db import transaction
from django.utils import timezone
from decimal import Decimal

from .models import IngestionBatch, RawRecord, ActivityRecord, Flag
from .parsers.sap import parse_sap_csv
from .parsers.utility import parse_utility_csv
from .parsers.travel import parse_travel_csv
from .normalizers.sap import normalize_sap_row
from .normalizers.utility import normalize_utility_row
from .normalizers.travel import normalize_travel_row
from .flags import run_flags


PARSER_MAP = {
    'SAP': parse_sap_csv,
    'UTILITY': parse_utility_csv,
    'TRAVEL': parse_travel_csv,
}

NORMALIZER_MAP = {
    'SAP': normalize_sap_row,
    'UTILITY': normalize_utility_row,
    'TRAVEL': normalize_travel_row,
}


@transaction.atomic
def run_ingestion_pipeline(batch: IngestionBatch, file_bytes: bytes) -> dict:
    """
    Main entry point. Processes an entire file for a batch.

    Returns summary dict: {processed, skipped, errors, flagged}
    The batch object is updated in place.
    """
    source_type = batch.source_type
    parser = PARSER_MAP[source_type]
    normalizer = NORMALIZER_MAP[source_type]

    processed = 0
    skipped = 0
    errors = 0
    flagged = 0
    notes = []

    # Track existing meter readings for overlap detection (utility only)
    # {meter_id: [(period_start, period_end, record_id)]}
    meter_periods = {}

    for parsed_row in parser(file_bytes):
        row_number = parsed_row.get('_row_number', processed + errors + skipped + 1)
        parse_error = parsed_row.get('_parse_error')

        # Always save the raw record for traceability
        raw_data = {k: v for k, v in parsed_row.items() if not k.startswith('_')}
        # Convert dates and Decimals to strings for JSON serialization
        raw_data_serializable = {}
        for k, v in raw_data.items():
            if hasattr(v, 'isoformat'):
                raw_data_serializable[k] = v.isoformat()
            elif isinstance(v, Decimal):
                raw_data_serializable[k] = str(v)
            else:
                raw_data_serializable[k] = v

        raw_record = RawRecord.objects.create(
            batch=batch,
            row_number=row_number,
            raw_data=raw_data_serializable,
            parse_error=parse_error,
        )

        if parse_error:
            errors += 1
            notes.append(f"Row {row_number}: parse error — {parse_error}")
            continue

        # Normalize
        try:
            normalized = normalizer(parsed_row)
        except Exception as e:
            errors += 1
            raw_record.parse_error = f"Normalization error: {e}"
            raw_record.save()
            notes.append(f"Row {row_number}: normalization error — {e}")
            continue

        # Skip non-consumption rows (e.g., SAP goods receipts)
        if normalized.get('skip'):
            skipped += 1
            notes.append(f"Row {row_number}: skipped — {normalized.get('skip_reason', '')}")
            continue

        # Extract normalization warnings for flag engine
        norm_warnings = normalized.pop('normalization_warnings', [])
        meta = {k: v for k, v in normalized.items() if k.startswith('_')}
        record_fields = {k: v for k, v in normalized.items() if not k.startswith('_')}

        # Create ActivityRecord
        activity_record = ActivityRecord.objects.create(
            tenant=batch.tenant,
            batch=batch,
            raw_record=raw_record,
            scope=record_fields['scope'],
            category=record_fields['category'],
            activity_value=record_fields['activity_value'],
            activity_unit=record_fields['activity_unit'],
            normalized_value=record_fields.get('normalized_value'),
            normalized_unit=record_fields.get('normalized_unit') or '',
            period_start=record_fields.get('period_start'),
            period_end=record_fields.get('period_end'),
            source_entity=record_fields.get('source_entity', ''),
            source_reference=record_fields.get('source_reference', ''),
            description=record_fields.get('description', ''),
            status=ActivityRecord.Status.PENDING,
        )

        # Utility overlap detection
        if source_type == 'UTILITY':
            meter_id = meta.get('_meter_id', '')
            if meter_id:
                ps = record_fields.get('period_start')
                pe = record_fields.get('period_end')
                if ps and pe and meter_id in meter_periods:
                    for (prev_start, prev_end, prev_id) in meter_periods[meter_id]:
                        if ps <= prev_end and pe >= prev_start:
                            Flag.objects.create(
                                activity_record=activity_record,
                                code='UTILITY_OVERLAPPING_PERIOD',
                                message=(
                                    f"Billing period {ps}–{pe} overlaps with record #{prev_id} "
                                    f"({prev_start}–{prev_end}) for meter {meter_id}"
                                ),
                                severity='WARNING',
                            )

                meter_periods.setdefault(meter_id, []).append(
                    (record_fields.get('period_start'),
                     record_fields.get('period_end'),
                     activity_record.id)
                )

        # Run flag rules
        all_flags = run_flags(source_type, record_fields, meta)

        # Add normalization warnings as WARNING flags
        for w in norm_warnings:
            all_flags.append({'code': 'NORMALIZATION_WARNING', 'message': w, 'severity': 'WARNING'})

        # Persist flags
        for flag_data in all_flags:
            Flag.objects.create(
                activity_record=activity_record,
                code=flag_data['code'],
                message=flag_data['message'],
                severity=flag_data['severity'],
                auto_generated=True,
            )

        # Update record status if it has flags
        if all_flags:
            activity_record.status = ActivityRecord.Status.FLAGGED
            activity_record.save(update_fields=['status'])
            flagged += 1
        else:
            processed += 1

    # Update batch summary
    total_rows = processed + skipped + errors + flagged
    batch.row_count = total_rows
    batch.error_count = errors
    batch.status = IngestionBatch.Status.DONE if errors < total_rows else IngestionBatch.Status.FAILED
    batch.processing_notes = '\n'.join(notes[:50])  # cap notes to avoid huge text
    batch.save()

    return {
        'processed': processed,
        'flagged': flagged,
        'skipped': skipped,
        'errors': errors,
        'total': total_rows,
    }
