"""
models.py — Breathe ESG data model

Design decisions documented here because this is where the real engineering is.

Architecture: shared-schema multi-tenancy (tenant_id on every row).
Alternative: schema-per-tenant (PostgreSQL schemas). Rejected because it adds
deployment complexity with no real benefit at prototype scale. If we had
thousands of tenants with data isolation SLAs, we'd revisit.

The normalized record (ActivityRecord) is the canonical unit of data.
Everything else exists to support its creation, review, and audit.
"""

from django.db import models
from django.contrib.auth.models import User


class Tenant(models.Model):
    """
    Top-level organizational unit. An enterprise client = one Tenant.
    Slug is used in API paths for human-readable routing without exposing PKs.
    """
    name = models.CharField(max_length=255)
    slug = models.SlugField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class IngestionBatch(models.Model):
    """
    One file upload = one IngestionBatch.

    Why track this separately from records?
    - Auditors ask "when did this data come in?" — batch answers that.
    - Analysts need to see all records from a single upload together.
    - Partial failures: some rows parse, some don't. Batch tracks aggregate health.

    source_type determines which parser runs. We don't try to auto-detect
    because misdetection would silently corrupt data.
    """

    class SourceType(models.TextChoices):
        SAP = 'SAP', 'SAP Fuel/Procurement'
        UTILITY = 'UTILITY', 'Utility Electricity'
        TRAVEL = 'TRAVEL', 'Corporate Travel'

    class Status(models.TextChoices):
        PROCESSING = 'PROCESSING', 'Processing'
        DONE = 'DONE', 'Done'
        FAILED = 'FAILED', 'Failed'

    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name='batches')
    source_type = models.CharField(max_length=20, choices=SourceType.choices)
    uploaded_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)
    filename = models.CharField(max_length=500)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PROCESSING
    )
    row_count = models.IntegerField(default=0)
    error_count = models.IntegerField(default=0)
    # Free-text error summary for failed batches
    processing_notes = models.TextField(blank=True)

    class Meta:
        ordering = ['-uploaded_at']

    def __str__(self):
        return f"{self.tenant.slug} / {self.source_type} / {self.uploaded_at:%Y-%m-%d}"


class RawRecord(models.Model):
    """
    Immutable copy of the exact source row.

    Why store this?
    Source-of-truth traceability. If our normalization logic has a bug,
    we can re-process from raw without asking the client to re-send the file.
    Auditors can verify what was actually in the source.

    raw_data is JSONField because SAP, utility, and travel CSVs have completely
    different column shapes. Forcing a unified schema here would be wrong —
    we'd either lose columns or have hundreds of nullable fields.

    parse_error: non-null means we couldn't even parse this row. It still gets
    stored so the analyst can see what failed.
    """
    batch = models.ForeignKey(
        IngestionBatch, on_delete=models.CASCADE, related_name='raw_records'
    )
    row_number = models.IntegerField()  # 1-indexed, matches the source file row
    raw_data = models.JSONField()       # exact source row as dict
    parse_error = models.TextField(null=True, blank=True)

    class Meta:
        unique_together = [('batch', 'row_number')]

    def __str__(self):
        return f"Row {self.row_number} / Batch {self.batch_id}"


class ActivityRecord(models.Model):
    """
    The canonical normalized emission activity record.

    This is what the analyst reviews, what gets locked for audit, and what
    (in a complete system) would be multiplied by emission factors to get CO2e.

    Design decisions:

    1. activity_value + activity_unit = what the source actually said.
       normalized_value + normalized_unit = what we converted it to.
       Both fields preserved so you can audit the conversion.

    2. scope: explicit field, not derived on read. Derivation happens in the
       normalizer once, at ingestion time. Storing it means queries are fast
       and the classification is auditable.

    3. status lifecycle: PENDING → (FLAGGED if flags exist) → APPROVED or REJECTED.
       is_locked = True when approved. Locked records cannot be edited.

    4. edit_history: JSONField array of {field, old_value, new_value, changed_by, changed_at}.
       Simple append-only log. Not a separate table because the query pattern is
       "show me the history for this record" — embedding is correct here.

    5. source_entity / source_reference: these are the identifiers from the source
       system. Plant code for SAP, meter ID for utility, employee ID for travel.
       Stored as text because we don't have foreign keys into client SAP systems.
    """

    class Scope(models.IntegerChoices):
        SCOPE_1 = 1, 'Scope 1 — Direct emissions'
        SCOPE_2 = 2, 'Scope 2 — Purchased electricity'
        SCOPE_3 = 3, 'Scope 3 — Value chain'

    class Category(models.TextChoices):
        # Scope 1
        FUEL_COMBUSTION = 'FUEL_COMBUSTION', 'Fuel Combustion'
        # Scope 2
        ELECTRICITY = 'ELECTRICITY', 'Purchased Electricity'
        # Scope 3
        BUSINESS_TRAVEL_AIR = 'BUSINESS_TRAVEL_AIR', 'Business Travel — Air'
        BUSINESS_TRAVEL_HOTEL = 'BUSINESS_TRAVEL_HOTEL', 'Business Travel — Hotel'
        BUSINESS_TRAVEL_GROUND = 'BUSINESS_TRAVEL_GROUND', 'Business Travel — Ground'
        PURCHASED_GOODS = 'PURCHASED_GOODS', 'Purchased Goods & Services'

    class ActivityUnit(models.TextChoices):
        LITERS = 'liters', 'Liters'
        KG = 'kg', 'Kilograms'
        TONNES = 'tonnes', 'Tonnes'
        KWH = 'kWh', 'Kilowatt-hours'
        MWH = 'MWh', 'Megawatt-hours'
        KM = 'km', 'Kilometers'
        NIGHTS = 'nights', 'Nights'
        CUBIC_METERS = 'm3', 'Cubic Meters'
        UNKNOWN = 'unknown', 'Unknown'

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending Review'
        FLAGGED = 'FLAGGED', 'Flagged — Needs Attention'
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'

    # Ownership and provenance
    tenant = models.ForeignKey(
        Tenant, on_delete=models.CASCADE, related_name='activity_records'
    )
    batch = models.ForeignKey(
        IngestionBatch, on_delete=models.CASCADE, related_name='activity_records'
    )
    raw_record = models.OneToOneField(
        RawRecord, on_delete=models.CASCADE, related_name='activity_record',
        null=True, blank=True  # null only if row had a parse error
    )

    # Classification
    scope = models.IntegerField(choices=Scope.choices)
    category = models.CharField(max_length=30, choices=Category.choices)

    # Activity data — what the source said
    activity_value = models.DecimalField(max_digits=15, decimal_places=4)
    activity_unit = models.CharField(max_length=20, choices=ActivityUnit.choices)

    # Normalized — what we converted to for consistency
    # For fuel: always liters. For electricity: always kWh. For travel: always km (or nights).
    normalized_value = models.DecimalField(
        max_digits=15, decimal_places=4, null=True, blank=True
    )
    normalized_unit = models.CharField(max_length=20, blank=True)

    # Time period this activity covers
    period_start = models.DateField(null=True, blank=True)
    period_end = models.DateField(null=True, blank=True)

    # Source system identifiers — stored as-is from source
    source_entity = models.CharField(
        max_length=255, blank=True,
        help_text='Plant code (SAP), Meter ID (utility), Employee ID (travel)'
    )
    source_reference = models.CharField(
        max_length=255, blank=True,
        help_text='Material doc number, account number, expense report name'
    )
    description = models.TextField(blank=True)

    # Review state
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    is_locked = models.BooleanField(default=False)

    # Audit trail
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    approved_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='approved_records'
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)

    # Edit history: [{field, old_value, new_value, changed_by, changed_at}]
    # Append-only. Never modified, only extended.
    edit_history = models.JSONField(default=list)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['tenant', 'status']),
            models.Index(fields=['tenant', 'scope']),
            models.Index(fields=['batch']),
            models.Index(fields=['period_start', 'period_end']),
        ]

    def __str__(self):
        return f"{self.category} / {self.activity_value} {self.activity_unit} / {self.period_start}"


class Flag(models.Model):
    """
    A specific problem identified with an ActivityRecord.

    Why separate table instead of JSONField on ActivityRecord?
    - Individual flags can be dismissed by analysts (future feature)
    - Querying "all records with flag X" is a join, not a JSON scan
    - Flag codes are stable identifiers that can be tested

    severity:
    - WARNING: suspicious but approvable. Analyst acknowledges and proceeds.
    - ERROR: must be resolved. Record cannot be approved in this state.
    """

    class Severity(models.TextChoices):
        WARNING = 'WARNING', 'Warning'
        ERROR = 'ERROR', 'Error'

    activity_record = models.ForeignKey(
        ActivityRecord, on_delete=models.CASCADE, related_name='flags'
    )
    code = models.CharField(max_length=50)   # e.g. 'SAP_UNKNOWN_UNIT'
    message = models.TextField()
    severity = models.CharField(max_length=10, choices=Severity.choices)
    auto_generated = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"[{self.severity}] {self.code} on record {self.activity_record_id}"


class AnalystComment(models.Model):
    """
    Free-text analyst notes on a record.
    Separate from rejection_reason (which is structured) and edit_history.
    Analysts use this for "checked with facilities team, confirmed meter reading".
    """
    activity_record = models.ForeignKey(
        ActivityRecord, on_delete=models.CASCADE, related_name='comments'
    )
    author = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']
