# Docker Compose Status — 2026-04-21

```
NAME               STATUS
topstep-api        Up (healthy)     0.0.0.0:8000->8000/tcp
topstep-postgres   Up (healthy)     0.0.0.0:5432->5432/tcp
topstep-redis      Up (healthy)     0.0.0.0:6379->6379/tcp
topstep-ui         Up (healthy)     0.0.0.0:3000->3000/tcp
```

## Issues Resolved During Stack-Up

1. **API uvicorn ModuleNotFoundError** — `pip install --prefix=/install` placed packages in
   `/install/lib/python3.11/site-packages/` but PYTHONPATH only included `/app`.
   Fixed by adding prefix site-packages to PYTHONPATH in `Dockerfile.api`.

2. **UI binding to container hostname** — Next.js standalone server defaulted to binding to
   the container's hostname instead of `0.0.0.0`. Fixed by setting `HOSTNAME=0.0.0.0`
   in `Dockerfile.ui`.

3. **UI healthcheck target** — `wget http://localhost:3000` fails inside Alpine when server
   binds to `0.0.0.0`. Changed healthcheck to target `http://0.0.0.0:3000`.

## All Services: HEALTHY
