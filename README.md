# DeployWatch

DeployWatch will monitor HTTP services on a schedule, record availability and
response times, and detect incidents.

**Status: early development.** Today you can log in and create, edit, pause and
delete monitors. Nothing is checked yet: scheduled checks, incidents and alerts
are not implemented.

## Run it locally

You need Docker Desktop (on Windows, with the WSL 2 backend).

```powershell
copy .env.example .env
docker compose up --build --wait
```

On macOS or Linux, use `cp` instead of `copy`.

- UI: http://localhost:5173 (log in with `ADMIN_PASSWORD` from your `.env` file)
- API docs: http://localhost:8000/api/docs

To have code changes sync into the containers, run `docker compose watch`.
To stop, run `docker compose down`. Your data is kept in a Docker volume.

## Tests and checks

With the stack running:

```powershell
docker compose exec api pytest
docker compose exec api ruff check .
docker compose exec api ruff format --check .
docker compose exec api mypy .

docker compose exec web npm test
docker compose exec web npm run lint
docker compose exec web npm run build
```

Backend tests use the real PostgreSQL container, in a separate database that is
created and dropped on each run.

## Stack

Python 3.14, FastAPI, SQLAlchemy, Alembic, PostgreSQL 18, React, TypeScript, Vite,
Tailwind CSS and Docker Compose. Lockfiles record the exact package versions.

## Limitations

- The Docker images are for development and are not hardened for public hosting.
- Login attempts are not rate limited and the login cookie is allowed over plain
  HTTP, so ports are bound to `127.0.0.1` only.

## Documentation

- [Architecture](docs/architecture.md)
- [ADR 0001: architecture](docs/adr/0001-architecture.md)
- [ADR 0002: login and deletion](docs/adr/0002-login-and-deletion.md)

## License

[MIT](LICENSE)
