# OpenMap

OpenMap is a collaborative fictional-world mapping platform inspired by OpenGeofiction and OpenStreetMap.

## Stack

- Frontend: React, Vite, TypeScript, MapLibre GL JS
- API: FastAPI, asyncpg
- Database: Neon PostgreSQL + PostGIS
- Hosting: GitHub Pages (frontend) + Render (API)

## Deployment

- Frontend: https://hwi0228.github.io/openmap/
- API: https://openmap-api.onrender.com
- GitHub Actions builds and deploys the frontend on pushes to `main`.
- Render runs only the FastAPI API service.

Enable GitHub Pages in repository settings and select **GitHub Actions** as the build and deployment source. The workflow is `.github/workflows/deploy-pages.yml`.

The API's `DATABASE_URL` is a secret and must be configured in Render's Environment settings. Never commit a real `.env` file or database URL.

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

Set `VITE_API_BASE_URL=http://localhost:8000` in `frontend/.env.local` when developing locally.

## Database

The initial schema migration is in `database/migrations/001_initial.sql`. It uses EPSG:3857 geometries and PostGIS-generated vector tiles.

## Current scope

This is the infrastructure and application skeleton. Authentication, editing transactions, changeset review, territory permissions, and wiki functionality are planned next.
