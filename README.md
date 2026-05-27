# Breathe ESG — Emissions Data Ingestion Platform

A Django + React prototype for ingesting, normalizing, and reviewing ESG emissions data
from three enterprise sources: SAP fuel/procurement, utility electricity, and corporate travel.

## Live Demo
- **Frontend**: [set after deploy]
- **API**: [set after deploy]
- **Credentials**: `analyst` / `breathe2024`

## Architecture

```
React SPA → Django REST Framework → PostgreSQL
```

Monolithic. Synchronous file processing. No message queues. See TRADEOFFS.md.

## Local Setup

### Prerequisites
- Python 3.11+
- PostgreSQL 14+
- Node.js 18+

### Backend

```bash
cd backend

# Create virtual environment
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Create .env file
cat > .env << EOF
SECRET_KEY=local-dev-secret-key
DEBUG=True
DB_NAME=breathe_esg
DB_USER=postgres
DB_PASSWORD=postgres
DB_HOST=localhost
DB_PORT=5432
CORS_ALLOWED_ORIGINS=http://localhost:3000
EOF

# Create database
createdb breathe_esg

# Run migrations
python manage.py migrate

# Create demo user + ingest sample data
python manage.py setup_demo --with-data

# Start server
python manage.py runserver
```

Backend runs at `http://localhost:8000`

### Frontend

```bash
cd frontend
npm install
npm start
```

Frontend runs at `http://localhost:3000`

## Deployment (Render)

1. Push to GitHub
2. New → Blueprint → connect repo → Render detects `render.yaml`
3. After services deploy, open the API service shell:
   ```bash
   python manage.py migrate
   python manage.py setup_demo --with-data
   ```
4. Set `REACT_APP_API_URL` in the frontend service to your API URL

## Sample Data

Three sample files in `backend/sample_data/`:
- `sap_mb51_sample.csv` — 15 SAP material document rows, mixed movement types
- `utility_bescom_sample.csv` — 17 utility billing rows, multiple meters
- `travel_concur_sample.csv` — 23 expense rows, domestic + international

The management command `setup_demo --with-data` ingests all three automatically.

## Documentation

- `MODEL.md` — Data model design and rationale
- `DECISIONS.md` — Every ambiguity resolved
- `TRADEOFFS.md` — Three things deliberately not built
- `SOURCES.md` — Real-world format research per source

## Key API Endpoints

```
POST /api/ingest/<SAP|UTILITY|TRAVEL>/   Upload a file
GET  /api/dashboard/                     Summary stats
GET  /api/batches/                       Ingestion batch list
GET  /api/records/?status=FLAGGED        Filtered record list
GET  /api/records/:id/                   Record detail
POST /api/records/:id/approve/           Approve and lock
POST /api/records/:id/reject/            Reject with reason
POST /api/records/:id/comment/           Add analyst comment
```
