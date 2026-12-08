# OpenMap

OpenMap is a collaborative fictional-world mapping platform inspired by OpenGeofiction and OpenStreetMap.

## Stack

- Frontend: React, Vite, TypeScript, MapLibre GL JS
- API: FastAPI, asyncpg
- Database: Neon PostgreSQL + PostGIS
- Hosting: Render (static frontend + API service)

## Local development

### API

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:DATABASE_URL="postgresql://USER:PASSWORD@HOST/DB?sslmode=require"
$env:CORS_ORIGINS="http://localhost:5173"
uvicorn app.main:app --reload --port 8000
```

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

Set `VITE_API_BASE_URL=http://localhost:8000` in `frontend/.env.local` if the API is not running at its default URL.

## Database

Apply migrations in order from `database/migrations/` to the Neon `openmap` database. The initial schema uses EPSG:3857 geometries for the fictional map canvas and PostGIS-generated vector tiles.

## Render

The root `render.yaml` defines:
- `openmap-api`: FastAPI web service
- `openmap-web`: static Vite frontend

The API's `DATABASE_URL` is a secret and must be supplied in Render's Environment settings. Never commit a real `.env` file or database URL.

## Current scope

This is the infrastructure and application skeleton. Authentication, editing transactions, changeset review, territory permissions, and wiki functionality are planned next.
