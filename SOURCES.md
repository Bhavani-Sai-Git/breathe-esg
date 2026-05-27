# SOURCES.md — Real-World Source Research

## Source 1: SAP Fuel/Procurement Data

### What format I researched
SAP Material Documents report (MB51) ALV grid flat file export.

### What I learned
SAP's MB51 report is the standard way plant controllers track material movements.
Running it requires access to SAP GUI (transaction MB51), selecting plant, date range,
and movement types. The ALV (ABAP List Viewer) grid offers "Export → Spreadsheet" or
"Export → Local file (CSV)" options.

Key discoveries:
1. **Column headers are locale-dependent.** A German SAP system exports "Buchungsdatum"
   (posting date), "Werk" (plant), "Bewegungsart" (movement type). English systems
   export "Posting Date", "Plant", "Movement Type". We maintain a mapping table for
   both.

2. **Number format is locale-dependent.** German locale: 1.234,50 (period=thousands,
   comma=decimal). English: 1,234.50. SAP quantities can be either. Our parser handles
   both by detecting which separator appears where.

3. **Movement types are the key to correct scope classification.** Without understanding
   movement types, you'd double-count or miss consumption entirely.
   - 101 = Goods receipt (inbound from vendor) — NOT consumption
   - 201 = Goods issue to cost center — IS consumption (Scope 1 for fuel)
   - 261 = Goods issue to production order — IS consumption
   - 301 = Transfer posting (plant-to-plant) — NOT consumption

4. **Units of Measure (UoM) are SAP internal codes.** Not ISO standard.
   "TO" = metric tonne (not "t"). "L" and "LT" both mean liter (system-dependent).
   "M3" = cubic meter. German clients also see "ST" (Stück = piece).

5. **Plant codes are opaque.** Plant 1000, 2000, 3000 are SAP internal site identifiers.
   Their meaning requires a master data lookup the client must provide.

### What our sample data looks like and why
`sample_data/sap_mb51_sample.csv` contains 15 rows spanning Jan–Mar 2024 for 4 plants.
It includes:
- **Normal consumption rows** (201/261): diesel, LPG, CNG, coal, furnace oil —
  covering common Indian industrial fuel types
- **One goods receipt (101)** for diesel: tests that our movement type filter correctly
  skips this and doesn't double-count
- **One zero-quantity row**: tests GENERAL_ZERO_OR_NEGATIVE flag
- **One very large quantity** (85,000L diesel): tests SAP_HIGH_QUANTITY spike flag
- **One transfer (301)**: tests handling of non-consumption movement types
- **One non-fuel material** (steel rods): tests PURCHASED_GOODS (Scope 3) classification
- **One packaging material**: tests that generic materials aren't misclassified as fuel

### What would break in real deployment
1. **Material master not available**: our fuel classification uses description
   keyword matching. A client whose material descriptions are in their SAP language
   (Marathi, Tamil) would need a separate material code → category mapping table.

2. **Large files**: a company with 50 plants processing daily material movements could
   have 50,000+ rows per quarter. Our synchronous pipeline would time out.

3. **XLSX format**: many SAP GUI exports default to .xls or .xlsx. We only handle
   CSV. Production would need openpyxl handling (trivial addition).

4. **Non-standard movement types**: custom SAP implementations often add Z-movement
   types (Z01, Z02) for company-specific flows. These would be flagged as unknown.

5. **Currency handling**: we store the local currency amount but don't convert.
   Clients with USD-denominated procurement would show INR amounts incorrectly if
   their SAP system runs in USD.

---

## Source 2: Utility Electricity Data

### What format I researched
Utility portal CSV export — specifically modeled on BESCOM (Bangalore Electricity
Supply Company) and TATA Power portal formats, which are representative of large
Indian C&I utility portals.

### What I learned
1. **Billing periods don't align with calendar months.** A meter read on Jan 3 and
   Feb 4 gives a 32-day billing period crossing the month boundary. This is
   standard practice. Forcing calendar-month alignment would require interpolation
   (splitting consumption proportionally) — a GHG accounting choice that analysts
   should make, not the ingestion pipeline.

2. **"Units" is the universal Indian term for kWh.** All state electricity board
   bills use "Units Consumed" to mean kWh. This is embedded in Indian electricity
   culture but technically ambiguous, so we flag it.

3. **HT vs LT tariff categories.** High Tension (HT) customers (large factories,
   commercial buildings) get different tariff structures than Low Tension (LT)
   residential/small commercial. For GHG purposes, the category doesn't affect
   the emission factor — the same grid intensity applies. But it's useful metadata
   for an analyst to verify the meter is correctly classified.

4. **Peak demand (kVA) is recorded separately from energy (kWh).** Demand charges
   are a billing concept; they don't affect emission calculations but appear in
   utility exports. We store them in the description.

5. **Multiple meters per building are common.** A large office building might have
   one HT connection for HVAC/lighting and a separate LT connection for the
   cafeteria. Both appear in the same utility account export. We track meter ID
   as `source_entity`.

### What our sample data looks like and why
`sample_data/utility_bescom_sample.csv` contains 17 rows across 7 meters/accounts.
It includes:
- **Regular monthly bills**: Koramangala office, 3 months of data — normal flow
- **Non-calendar billing periods**: Electronics City plant (bills start on 3rd of
  month) — tests period handling
- **Overlapping periods**: Gurugram data center has Feb 1–15 and Feb 10–Mar 10,
  which overlap — tests UTILITY_OVERLAPPING_PERIOD flag
- **Very high consumption**: Gurugram data center at 1,250,000 kWh —
  tests UTILITY_HIGH_CONSUMPTION flag (realistic for a data center)
- **Missing peak demand**: Hyderabad warehouse — tests nullable field handling
- **Multiple meters for same city** (Chennai): manufacturing plant + canteen —
  tests that different meters don't interfere with each other's overlap detection

### What would break in real deployment
1. **PDF bills**: Many smaller facility managers still only have PDF bills. We don't
   handle PDF. Production needs a PDF extraction layer (pdfplumber + template-based
   extraction per utility, or a commercial OCR service).

2. **Multi-page exports**: Large accounts with hundreds of meters would export
   multi-sheet XLSX, not a simple CSV. Production needs XLSX handling.

3. **Retroactive corrections**: Utilities sometimes issue revised bills for previous
   periods. Our overlap detection flags this correctly, but the analyst workflow for
   handling a corrected bill (void the old record, approve the new one) isn't
   fully built out.

4. **DISCOMs with unusual formats**: India has 40+ state DISCOMs. Our column alias
   table covers the most common formats but won't handle every utility portal.
   Production needs a configurable format profile per utility.

---

## Source 3: Corporate Travel Data

### What format I researched
Concur Standard Expense Report export (CSV). Concur is the dominant enterprise T&E
platform in Indian IT services companies, banks, and large corporates. The Standard
Export is accessible from Concur Intelligence reporting module.

I also reviewed Navan's export format (formerly TripActions). The column names differ
but the data structure is identical — our alias mapping table covers both.

### What I learned
1. **One trip = multiple rows.** A 3-day client visit to Delhi from Mumbai generates
   at minimum 4 rows: flight out, hotel ×3 nights (sometimes one row per night,
   sometimes one row total), taxi/cab ×3 days, flight back. The expense report
   groups them under a Report Name but each row is independent in the export.

2. **Distances are rarely given.** Concur records what you paid, not how far you
   went. For flights, you get origin/destination (sometimes city names, sometimes
   IATA codes, sometimes neither). For taxis/Uber, you sometimes get distance if
   the receipt included it. For trains, distance is almost never given.

3. **Expense types are company-configured, not standardized.** "Airfare" is standard
   Concur. But companies customize categories: some use "Domestic Air", "International
   Air"; some use "Flight - Economy", "Flight - Business". Our keyword matching
   covers the common patterns.

4. **Currency is whatever the employee paid in.** A Mumbai-based employee traveling
   to London pays hotel in GBP, taxi in GBP, airfare in INR (booked through Indian
   travel desk). The export has mixed currencies. For GHG purposes, the currency
   doesn't affect emission calculations (distance is what matters), but amount-based
   proxies (when distance is unavailable) have currency issues.

5. **Haversine vs actual flight distance.** Great-circle distance (haversine) is
   shorter than actual flight path distance (which routes around controlled airspace,
   follows airways). DEFRA and most GHG protocols use great-circle distance explicitly
   to avoid this complexity and ensure comparability.

### What our sample data looks like and why
`sample_data/travel_concur_sample.csv` contains 23 rows across 7 expense reports.
It includes:
- **Domestic round trips** (BOM-DEL, BLR-HYD, MAA-CCU): tests IATA lookup,
  haversine calculation, domestic classification
- **International round trips** (BOM-LHR, BOM-DXB-SIN): tests long-haul
  classification, multi-leg trip handling
- **Hotel with nights** (Marriott New Delhi, 2 nights): normal hotel row
- **Hotel without nights** (Marina Bay Sands, Singapore, 4 nights in SGD):
  tests both foreign currency flag and — since nights field IS present — normal
  hotel normalization
- **Ground transport with distance** (Ola Cabs, 22km): normal case
- **Ground transport without distance** (Black Cab London): tests
  TRAVEL_MISSING_DISTANCE flag and amount-as-proxy fallback
- **Train with distance** (Mumbai-Pune, 148km): tests train classification as ground
- **Unclassifiable expense** ("Meals"): tests TRAVEL_UNCLASSIFIED_TYPE flag
- **Unknown airports** (row 23): origin="Unknown City" — tests TRAVEL_UNKNOWN_AIRPORT
  and TRAVEL_MISSING_DISTANCE flags

### What would break in real deployment
1. **IATA lookup gaps**: we cover 80 airports. A client with routes to tier-2 Indian
   cities (Coimbatore: CJB, Tiruchirappalli: TRZ) or smaller international airports
   would get TRAVEL_UNKNOWN_AIRPORT flags. Production: full OurAirports.com database
   (~7,500 airports).

2. **Booked vs expensed**: the expense report shows what was approved for
   reimbursement, not actual travel. An employee who upgrades their own ticket
   and doesn't expense the premium doesn't show correctly. For corporate emissions,
   this is usually acceptable — GHG Protocol allows expense-report-based Scope 3 Cat. 6.

3. **Multi-currency aggregation**: for amount-based proxies (when distance is
   unavailable), mixed currencies make totals meaningless. Production needs FX
   integration or a standard fallback currency.

4. **Personal vs business travel**: if the expense system is used for personal
   expenses too, non-business items would pollute the data. In practice, most
   corporate Concur deployments have category-level expense policies that prevent
   this, but it's a data quality risk.
