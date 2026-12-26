# DeployWatch

DeployWatch will monitor HTTP services on a schedule, record availability and
response times, and detect incidents.

**Status: early development.** What works today is the project skeleton: a web
page that reports whether the API and its database are reachable. Monitoring,
incidents and alerts are not implemented yet.

## Run it locally

You need Docker Desktop (on Windows, with the WSL 2 backend).

```powershell
copy .env.example .env
docker compose up --build --wait
```

On macOS or Linux, use `cp` instead of `copy`.

- UI: http://localhost:5173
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

Backend tests use the real PostgreSQL container.

## Stack

Python 3.14, FastAPI, SQLAlchemy, PostgreSQL 18, React, TypeScript, Vite,
Tailwind CSS and Docker Compose. Lockfiles record the exact package versions.

## Limitations

- The Docker images are for development and are not hardened for public hosting.
- There is no authentication, so ports are bound to `127.0.0.1` only.

## Documentation

- [Architecture](docs/architecture.md)
- [ADR 0001: architecture decisions](docs/adr/0001-architecture.md)

## License

[MIT](LICENSE)
