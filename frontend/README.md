# LEGACYX Frontend

Enterprise dark-first React + TypeScript + Vite + Tailwind CSS workbench for **LEGACYX**.

## Scripts

```bash
cd frontend
npm install
npm run dev         # Start Vite dev server on http://localhost:5173
npm run typecheck   # Run TypeScript strict type verification
npm run test        # Run Vitest layout and routing tests
npm run build       # Build production bundle
```

## Environment

Configure `VITE_API_BASE_URL` (defaults to `http://localhost:8000` in development) to connect to the FastAPI backend.
