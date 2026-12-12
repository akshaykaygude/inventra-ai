# Frontend setup

Use Node.js 24 LTS and npm. With the existing backend installed, provision an
Admin and apply Alembic migrations as described in the repository README. Start
the backend from the repository root.

```bash
python -m uvicorn inventra_ai.main:app --host 127.0.0.1 --port 8000
```

Install from the lockfile and start Vite.

```bash
cd frontend
npm ci
npm run dev
```

Open `http://127.0.0.1:5173`. Vite routes `/api` to the loopback backend.
Use an untracked frontend environment file to change the development proxy
target. Keep the deployed API and browser on the same origin. Build static
assets with `npm run build`. The repository does not provision production hosting.
