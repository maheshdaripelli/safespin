# SafeSpin24 V8 — Customer Website and ByrdView Owner Portal

Two experiences share one FastAPI backend and time-based machine simulation:
- Customer website: http://localhost:5173/
- Owner portal: http://localhost:5173/owner
- Availability API: http://localhost:8000/api/public/stores

Backend: from `backend/`, install `requirements.txt`, copy `.env.example` to `.env`, set your Groq key, and run `uvicorn main:app --reload --port 8000`.
Frontend: from `frontend/`, run `npm install` and `npm run dev`. If necessary configure `VITE_API_URL` to point to the backend.
If you already have the repo running, use `git pull` and restart both services. Do not overwrite your existing `.env` or local SQLite database.

The current equipment telemetry, incidents and agent outcomes are synthetic. Customer reservations and payments are not enabled; CCTV and commercial equipment integrations require provider access. Sign-up/login use SQLite prototype accounts, but backend authorization and tenant isolation are not enforced; **do not publicly deploy or use real customer credentials**. Local development only. Browser/build verification remains required.
