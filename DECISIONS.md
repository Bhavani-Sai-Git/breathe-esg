# DECISIONS.md — Every Ambiguity Resolved

## SAP Export Format

**Ambiguity:** SAP has four export mechanisms: IDoc, OData/BAPI, ABAP report flat file, ALV grid CSV.

**Decision:** SAP ALV flat file CSV from MB51 (Material Documents report).

**Reasoning:**
- IDoc is used for system-to-system ERP integration, not ad-hoc data exports. A
  sustainability team pulling fuel data would never use IDoc.
- OData/BAPI requires SAP NetWeaver Gateway configuration, authentication setup, and
  live API access. This doesn't exist as a "file you send us" scenario.
- ALV grid export is what actually happens: a plant controller runs MB51, selects
  date range and plant, and exports to CSV or XLSX. We handle CSV.
- MB51 is the standard material documents report. It shows goods receipts (101),
  goods issues to cost centers (201), and production consumptions (261) — all of
  which are relevant for fuel/procurement emissions tracking.

**What I'd ask the PM:** "Do clients export manually or do they have automated ETL?
If automated, should we support OData polling as a second ingestion mode?"

**What I ignored:** IDoc format, OData live API, SAP HANA direct DB connections,
BW/BEx report exports, and multi-language SAP systems beyond German/English.

---

## SAP Movement Type Filtering

**Ambiguity:** MB51 exports include all movement types. Some represent consumption;
some represent inbound stock; some are internal transfers.

**Decision:** Movement type 101 (goods receipt) rows are skipped — not persisted as
ActivityRecords. Movement types 201 and 261 (goods issues) are treated as consumption.
Unknown movement types are flagged with a WARNING and treated as consumption.

**Reasoning:** Including goods receipt (101) would double-count. If you receive 10,000L
of diesel and then issue 10,000L to a cost center, those are two separate documents in
MB51. Counting both would double the emission. The correct record is the issue (201).

**What I ignored:** Return deliveries (122), stock transfers (301/311), scrapping (551).
These edge cases need client-specific configuration.

---

## SAP Scope Classification

**Ambiguity:** MB51 doesn't tell you if a material is fuel (Scope 1) or a purchased
good (Scope 3 Cat. 1). You'd normally query the material master.

**Decision:** Keyword matching on material description field. Diesel, petrol, LPG,
CNG, coal, furnace oil, etc. → FUEL_COMBUSTION (Scope 1). Everything else → PURCHASED_GOODS (Scope 3).

**Reasoning:** We don't have access to the client's material master (SAP MM module).
Keyword matching on the description is a reasonable heuristic for a prototype. In
production, we'd request a material master extract or implement a commodity code
lookup table that the client configures once.

**What I'd ask the PM:** "Can we get a one-time export of the material master for their
key materials, or should we build a UI for analysts to map material codes to categories?"

---

## Utility Export Format

**Ambiguity:** Electricity data comes as PDF bills, Green Button XML, or portal CSV.

**Decision:** Portal CSV export.

**Reasoning:**
- PDF parsing (pdfplumber, camelot) is brittle and utility-specific. Different utilities
  lay out bills completely differently. This would be a 2-week project on its own.
- Green Button is a US standard. Not widely adopted in India (BESCOM, TATA Power,
  Adani all use proprietary portal exports).
- Portal CSV is what Indian enterprise facilities teams actually do: log in to their
  utility's web portal, select date range, download CSV. This is the realistic shape.

**What I ignored:** Green Button XML, PDF bill parsing, utility API integrations
(some large utilities offer APIs, but adoption is low), demand response data.

---

## Utility Unit Handling

**Ambiguity:** Indian utility portals often export consumption as "Units" — a
colloquial term that could mean kWh or something else.

**Decision:** "Units" = kWh. Flagged with UTILITY_UNIT_AMBIGUOUS (WARNING severity).
Analyst must verify but can approve.

**Reasoning:** In Indian electricity billing, "Units" universally means kWh. This is
standard usage across all state electricity boards. However, it's technically ambiguous
in an international context, so we flag it rather than silently assuming.

---

## Travel Export Format

**Ambiguity:** Concur vs Navan vs proprietary expense systems.

**Decision:** Concur Standard Export CSV (expense report format).

**Reasoning:** Concur is the dominant enterprise travel and expense platform in
Indian corporates (used by most IT services companies, large banks, etc.). The
Standard Export format is well-documented and stable across Concur versions. Navan
uses a very similar CSV structure — our column alias mapping handles both with minor
additions.

**What I ignored:** Concur API (requires OAuth, out of scope for prototype), SAP
Concur integration mode, Navan-specific fields, travel booking data (we're ingesting
expense reports, not booking confirmations).

---

## Flight Distance Calculation

**Ambiguity:** Concur exports sometimes have origin/destination cities, sometimes
IATA codes, sometimes nothing.

**Decision:** Extract 3-letter IATA codes from origin/destination fields using regex.
Compute great-circle distance using the haversine formula. Cover 50+ Indian airports
and 30+ major international hubs. Unknown IATA codes → ERROR flag.

**Reasoning:**
- Great-circle distance is the industry standard proxy (DEFRA, ICAO). It's shorter
  than actual flight paths but universally used for emission factor application.
- IATA code extraction with regex covers the common formats: "BOM", "BOM-DEL",
  "BOM to DEL", "Mumbai (BOM)".
- The 80-airport lookup table covers >95% of likely Indian corporate travel.

**What I'd ask the PM:** "For the airports we don't cover, should we prompt analysts
to enter the distance manually, or integrate a full airport database?"

---

## Hotel Emission Proxy

**Ambiguity:** Hotel emission factors require number of nights. Concur often has only
the total spend.

**Decision:** Use nights if present in the export. If absent, store the spend amount
with an ERROR flag — cannot compute emission without nights.

**Reasoning:** We cannot derive nights from spend reliably (room rates vary too much
across cities, star ratings, and seasons). Flagging as ERROR is correct — the record
is genuinely incomplete for emission calculation purposes.

---

## Synchronous vs Async Processing

**Ambiguity:** File processing could be synchronous (blocks the HTTP request) or
async (Celery/Redis queue).

**Decision:** Synchronous. File processed in the request cycle. Max ~10MB / ~10k rows.

**Reasoning:**
- For a prototype, synchronous is simpler to deploy, debug, and explain.
- Our target file sizes (a few hundred rows of SAP data, utility bills, expense
  reports) are well within synchronous limits.
- Celery adds a broker (Redis or RabbitMQ), a worker process, and retry logic — three
  new infrastructure components for a 4-day prototype.
- Tradeoff documented explicitly in TRADEOFFS.md.

---

## Authentication

**Decision:** Single demo user (analyst/breathe2024), no per-request authentication.
Tenant is hardcoded to demo-corp.

**What I'd ask the PM:** "Is multi-tenant isolation a day-1 requirement or is this
initially single-tenant per deployment? That changes the auth architecture significantly."

---

## Approval Blocking on ERROR Flags

**Decision:** Records with ERROR-severity flags cannot be approved. The API returns 400
with the blocking flag codes. Analysts must either resolve the error (edit the record)
or reject it.

**Reasoning:** An ERROR flag means the record is missing information needed for
emission calculation (unknown unit, no distance, no night count). Approving such a
record would give auditors a locked row that cannot produce a valid emission figure.
It's better to force resolution than allow silent incompleteness.

**Alternative considered:** Allow approval with acknowledgment (like WARNINGs). Rejected
because the distinction between WARNING and ERROR would become meaningless.

---

## Edit History Implementation

**Decision:** JSONField append-only array on ActivityRecord, not a separate audit table.

**Reasoning:** The query pattern is always "all edits for this record." A separate
table would require a join query; a JSON field requires a simple read. At record-level
scale (at most 10-20 edits per record in practice), embedded JSON is correct.

**What I'd ask the PM:** "Do auditors need to export a full audit log across all
records? If yes, a separate audit table is better for that query."
