# TRADEOFFS.md — Three Things I Deliberately Did Not Build

## 1. Asynchronous File Processing (Celery + Redis)

**What I built instead:** Synchronous processing. The HTTP POST to `/api/ingest/`
blocks until the entire file is parsed, normalized, flagged, and saved. Response time
is proportional to file size.

**Why I didn't build it:**
Celery requires a message broker (Redis or RabbitMQ), a worker process, a result
backend, retry logic, and state polling from the frontend. That's 4-5 new infrastructure
components and roughly 2 days of work for a 4-day prototype.

The realistic file sizes for this use case — a quarterly SAP MB51 export, monthly
utility bills, quarterly expense reports — are hundreds to low-thousands of rows.
At that scale, synchronous processing completes in under 5 seconds. The tradeoff is
correct for the prototype.

**When this breaks:** Files larger than ~10MB or ~10,000 rows. The server's request
timeout will kill long-running requests. We document this limit in the UI with a
warning banner on the upload page.

**What the production path looks like:**
1. POST to `/api/ingest/` creates the batch record and immediately returns `batch_id`
2. File bytes stored in S3 or similar object storage
3. Celery task triggered with batch_id and S3 key
4. Frontend polls `/api/batches/{id}/` every 2s until status changes from PROCESSING
5. Batch status updated by Celery task on completion

This is a clean migration path — the pipeline code (`pipeline.py`) is already
separated from the view, so adding the async wrapper requires no model changes.

---

## 2. Emission Factor Computation and CO₂e Output

**What I built instead:** Normalized activity data with scope/category classification.
The platform correctly stores, for example, "12,450 kWh of purchased electricity for
meter MTR-KR-0045, billing period Jan 2024." It does not multiply by a grid emission
factor to produce a CO₂e figure.

**Why I didn't build it:**
Emission factor selection is a domain decision, not an engineering decision, and it's
highly non-trivial to get right:
- **Scope 2 electricity** (location-based vs market-based method) requires the correct
  regional grid emission factor (India: CEA grid factor, varies by state and year).
  Market-based method requires RECs or supplier-specific factors.
- **Scope 1 fuel combustion** requires fuel-type-specific factors (diesel ≠ HSD ≠
  aviation fuel), combustion efficiency, and sometimes oxidation factors.
- **Scope 3 travel** requires DEFRA factors that vary by flight class (domestic,
  short-haul, long-haul) and seat class (economy, business).

Getting these wrong produces numbers that fail audit. Getting them right requires
a configurable factor library that changes annually (IPCC updates, CEA updates).

The correct architecture stores clean activity data (what this platform does) and
applies factors in a separate computation layer. This is how real GHG platforms work:
data ingestion is decoupled from factor application.

**What the production path looks like:**
1. `EmissionFactor` model: `{category, unit, factor_value, factor_unit, source, valid_from, valid_to}`
2. Nightly job applies factors to approved ActivityRecords → creates `EmissionResult` records
3. Reporting layer aggregates EmissionResults for TCFD/CDP/GRI disclosure

---

## 3. Role-Based Access Control (RBAC)

**What I built instead:** A single demo user (analyst) with full access to all
operations. No per-user tenant scoping. No role hierarchy.

**Why I didn't build it:**
A real ESG platform needs at least three roles:
- **Data Uploader**: can ingest files, cannot approve
- **Analyst**: can review, edit, approve, reject; cannot delete batches
- **Auditor (read-only)**: can view and export locked records only

Implementing this correctly requires:
- Django custom user model with tenant FK
- Permission classes in DRF for each endpoint
- Possibly row-level security at the database level (PostgreSQL RLS)
- Frontend conditional rendering based on role

This is 2-3 days of work that would add no visible functionality to the demo. The
data model already supports multi-tenancy (tenant FK on all entities). The API views
already have a `get_demo_tenant()` hook that can be replaced with
`request.user.tenant` in one line per view.

**What the production path looks like:**
1. Extend `User` with `tenant FK` and `role` field
2. Replace `get_demo_tenant()` with `request.user.tenant` in all views
3. Add `TenantPermission` DRF permission class: rejects requests where
   `request.user.tenant != object.tenant`
4. Add `RolePermission` class per endpoint: Uploaders can POST to ingest,
   cannot POST to approve/reject

The migration is mechanical. The data model is already correct.
