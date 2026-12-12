# Frontend testing

Run the standard checks from the frontend directory.

```bash
npm ci
npm run lint
npm run typecheck
npm run test
npm run build
```

Vitest covers contract and isolated component behavior. Playwright uses
actual Vite, FastAPI and an isolated PostgreSQL database with pgvector. For
the managed browser run, supply the environment variables used in CI,
apply migrations, seed an Admin with `frontend/e2e/seed.py`, and run
`npm run e2e` from the frontend directory. Use fictional credentials and
the explicitly named disposable database accepted by the seed script.

The protected backend quality job also runs frontend verification and the
browser suite. Playwright traces are disabled. Screenshots can be saved
to an ignored artifact directory with `INVENTRA_E2E_SCREENSHOTS`. The
test browser channel can be set with `INVENTRA_E2E_BROWSER`.
