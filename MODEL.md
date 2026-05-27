# MODEL.md — Data Model Documentation

## Overview

The data model has one job: transform messy, heterogeneous enterprise source data into
a clean, auditable, scope-classified activity record — and preserve enough provenance
information that every number can be traced back to its origin.

---

## Entities

### Tenant
The organizational root. One enterprise client = one Tenant. All other entities carry a
`tenant_id` foreign key. We use shared-schema multi-tenancy (one PostgreSQL database,
tenant column on every row) rather than schema-per-tenant.

**Why shared-schema?**
At this scale (a few enterprise clients, thousands of records each), schema-per-tenant
adds deployment and migration complexity with no meaningful benefit. PostgreSQL row-level
security would be the next step before production. Noted in TRADEOFFS.md.

```
Tenant
├── id
├── name         "Demo Corp Ltd"
└── slug         "demo-corp"   (used in API paths)
```

---

### IngestionBatch
One file upload = one IngestionBatch. Created before processing begins so we have a
record even if the pipeline fails.

```
IngestionBatch
├── id
├── tenant           FK → Tenant
├── source_type      SAP | UTILITY | TRAVEL
├── uploaded_by      FK → User (nullable)
├── uploaded_at      timestamp
├── filename         original filename, stored for traceability
├── status           PROCESSING | DONE | FAILED
├── row_count        total rows attempted
├── error_count      rows that failed to parse or normalize
└── processing_notes free-text error summary (first 50 errors)
```

**Why track batches separately from records?**
Three reasons: (1) Auditors ask "when did this data arrive?" (2) Analysts need to see
all records from one upload together. (3) Partial failure tracking — 8 rows parsed
successfully, 2 had errors — is batch-level, not record-level information.

---

### RawRecord
An immutable copy of the exact source row, stored as JSON.

```
RawRecord
├── id
├── batch          FK → IngestionBatch
├── row_number     1-indexed row in source file
├── raw_data       JSONField — the row exactly as parsed, before normalization
└── parse_error    nullable text — set if the row could not be parsed at all
```

**Why JSONField instead of typed columns?**
SAP, utility, and travel CSV rows have completely different shapes. A unified typed
schema would either lose columns (information loss) or have hundreds of nullable fields
(misleading schema). JSON preserves the exact source data without imposing false
structure. The cost is that raw data is not queryable column-by-column — but we never
need to query raw fields; we query the normalized ActivityRecord instead.

**Why is this immutable?**
If our normalization logic has a bug and we fix it, we need to re-process from the
original data. Overwriting raw data would permanently lose the source of truth. The
RawRecord is the audit anchor for the entire pipeline.

---

### ActivityRecord
The canonical normalized emission activity record. This is the central entity.

```
ActivityRecord
├── id
├── tenant           FK → Tenant
├── batch            FK → IngestionBatch
├── raw_record       OneToOne FK → RawRecord (nullable only for parse errors)
│
├── -- Classification
├── scope            1 | 2 | 3 (GHG Protocol scope)
├── category         FUEL_COMBUSTION | ELECTRICITY | BUSINESS_TRAVEL_AIR |
│                    BUSINESS_TRAVEL_HOTEL | BUSINESS_TRAVEL_GROUND | PURCHASED_GOODS
│
├── -- Activity data (what the source said)
├── activity_value   Decimal(15,4)
├── activity_unit    liters | kg | tonnes | kWh | MWh | km | nights | m3 | unknown
│
├── -- Normalized (what we converted to)
├── normalized_value Decimal(15,4) — nullable if normalization failed
├── normalized_unit  the target unit for this category
│
├── -- Time period
├── period_start     date
├── period_end       date
│
├── -- Source identifiers (as-is from source)
├── source_entity    plant code | meter ID | employee ID
├── source_reference material doc number | account number | expense report name
├── description      human-readable description assembled during normalization
│
├── -- Review state
├── status           PENDING | FLAGGED | APPROVED | REJECTED
├── is_locked        bool — true after approval, prevents edits
│
├── -- Audit trail
├── created_at, updated_at
├── approved_by      FK → User (nullable)
├── approved_at      timestamp (nullable)
├── rejection_reason text
└── edit_history     JSONField — [{field, old_value, new_value, changed_by, changed_at}]
```

**Scope classification:**
- Scope 1: Direct emissions from owned/controlled sources. SAP fuel consumption rows
  (movement type 201/261) for fuel materials (diesel, LPG, CNG, coal). Inferred from
  material description heuristics (production: material master lookup).
- Scope 2: Purchased electricity. All UTILITY source records.
- Scope 3 Cat. 1: Purchased goods from SAP (non-fuel materials).
- Scope 3 Cat. 6: All TRAVEL source records (GHG Protocol Category 6).

**Two-column unit design:**
`activity_value` + `activity_unit` = what the source said (e.g., 500 L, 12450 Units).
`normalized_value` + `normalized_unit` = what we computed (e.g., 500 liters, 12450 kWh).
Both are stored separately. We never overwrite the source value. If normalization is
wrong, both values are visible and the discrepancy is auditable.

**Normalization targets by category:**
| Category | Normalized Unit | Reason |
|---|---|---|
| FUEL_COMBUSTION | liters (liquids) / kg (solids) | IPCC emission factors are per-liter or per-kg |
| ELECTRICITY | kWh | Standard GHG Protocol Scope 2 unit |
| BUSINESS_TRAVEL_AIR | km | DEFRA/ICAO emission factors are per passenger-km |
| BUSINESS_TRAVEL_HOTEL | nights | Standard hotel emission factor unit |
| BUSINESS_TRAVEL_GROUND | km | Standard ground transport factor unit |

**`edit_history` as JSONField:**
We chose a JSONField append-only log over a separate audit table. Reason: the query
pattern is always "give me all edits for this record" — a JSON fetch versus a join on
a filtered audit table. At prototype scale and with records having at most a few edits,
embedded JSON wins. At large scale (millions of records, regulatory audit export needs),
we'd move this to a separate `RecordAuditLog` table.

**`is_locked` + `approved_at`:**
Once approved, `is_locked = True` is set. The API rejects any PATCH requests on locked
records. `approved_by` and `approved_at` are set atomically with the lock. This is the
record's "chain of custody" proof for auditors.

---

### Flag
A specific quality issue on an ActivityRecord.

```
Flag
├── id
├── activity_record   FK → ActivityRecord
├── code              e.g. "SAP_UNKNOWN_UNIT", "UTILITY_OVERLAPPING_PERIOD"
├── message           human-readable explanation
├── severity          WARNING | ERROR
├── auto_generated    bool (true = raised by pipeline, false = analyst-added)
└── created_at
```

**Why a separate table, not a JSONField on ActivityRecord?**
Flags are queryable: "how many records have SAP_UNKNOWN_UNIT across all batches?" is a
standard aggregate query. JSON scanning is slow and not indexable for this use case.
Flags also have individual severity — a record can have two WARNINGs and one ERROR, and
the approval logic needs to check severity at the individual flag level.

**ERROR vs WARNING:**
- ERROR: the record cannot be meaningfully used for emission calculation. Approval is
  blocked until resolved (analyst must reject or fix the underlying data).
- WARNING: suspicious but not necessarily wrong. Analyst acknowledges and can approve.

---

### AnalystComment
Free-text notes attached to a record.

```
AnalystComment
├── id
├── activity_record   FK → ActivityRecord
├── author            FK → User (nullable)
├── text
└── created_at
```

Separate from `rejection_reason` (which is a structured field on the record) and
`edit_history` (which tracks field changes). Comments are the analyst's working notes:
"called facilities team, confirmed meter 0045 reading is correct."

---

## Entity Relationships

```
Tenant
  └── IngestionBatch (many)
        └── RawRecord (many)
              └── ActivityRecord (one-to-one)
                    ├── Flag (many)
                    └── AnalystComment (many)
```

ActivityRecord also has a direct FK to Tenant (denormalized from Batch) for efficient
per-tenant queries without joining through Batch.

---

## Indexes

```sql
CREATE INDEX ON ingestion_activityrecord (tenant_id, status);
CREATE INDEX ON ingestion_activityrecord (tenant_id, scope);
CREATE INDEX ON ingestion_activityrecord (batch_id);
CREATE INDEX ON ingestion_activityrecord (period_start, period_end);
```

These cover the four most common query patterns:
1. Analyst dashboard: all records for tenant by status
2. Scope breakdown: all records for tenant by scope
3. Batch detail: all records for a batch
4. Time-range queries: records within a reporting period

---

## Multi-tenancy

Every query is scoped to the authenticated user's tenant. In this prototype, we use a
single demo tenant resolved by slug. In production:

1. User model extended with `tenant` FK
2. Every API view calls `ActivityRecord.objects.filter(tenant=request.user.tenant)`
3. Django REST Framework permission class enforces tenant match on all writes
4. Database-level row security (PostgreSQL RLS) as defence-in-depth

The data model is already correct for multi-tenancy — `tenant_id` is on every
queryable entity. Only the auth layer is simplified in this prototype.
