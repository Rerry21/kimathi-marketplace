# Kimathi Marketplace API (Python)

A Python (FastAPI) version of `Backend/`. It serves the same URLs, status codes,
JSON and error messages, uses the same database and the same `.env` variables,
and accepts tokens issued by the Node server, so the React app needs no changes.

## Setup (PowerShell)

```powershell
cd Backend-py
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env   # then fill it in, or copy Backend\.env
```

## Run

```powershell
uvicorn main:app --reload --port 5000
```

To let phones on your network reach it and hide the `server` header, as the Node
server does:

```powershell
uvicorn main:app --reload --host 0.0.0.0 --port 5000 --no-server-header
```

Or `python main.py`, which uses `PORT` from `.env` (default 5000).

## Layout

- `main.py`: the app, route mounting and startup log lines.
- `config/`: settings, database pool, CORS, email (Resend), Cloudinary.
- `compat/`: Express behaviour: route matching, JSON body parsing, helmet and
  CORS headers, `res.json` output, ETags, error replies.
- `dependencies/`: `requireAuth`, `requireAdmin` and the rate limiters.
- `services/`: the controllers and their SQL, copied from `Backend/src/controllers`.
- `routers/`: one file per area, in the same order as the Express routes.
