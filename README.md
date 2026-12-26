# DeployWatch

DeployWatch checks HTTP services on a schedule, records whether they respond and
how quickly, and opens an incident when one keeps failing.

**Status: early development.** Today you can manage monitors, have them
checked on a schedule, and see incidents and in-app alerts. History charts are
not implemented yet, and alerts are not sent by email or webhook.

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

## Try it with the demo service

The stack includes a service you can break on purpose. Add a monitor for
`http://demo:9000/` with a 30-second interval, then switch the service's
behavior. The monitor changes at its next check, and an incident opens or
resolves after two checks in a row agree:

```powershell
curl.exe -X POST http://localhost:9000/mode/error
curl.exe -X POST http://localhost:9000/mode/slow
curl.exe -X POST http://localhost:9000/mode/healthy
```

On macOS or Linux, use `curl` instead of `curl.exe`.

## What a check means

| Result | Meaning |
|---|---|
| Up | The service answered with an expected HTTP status. |
| Down | It answered with another status, or did not answer properly in time. |
| Not checked | DeployWatch refused to send the request because the address is private. This says nothing about the service. |

Response time runs from the start of the DNS lookup until the response headers
arrive. Redirects are not followed, and response bodies are not read.

## What an incident means

By default, two failed checks in a row open an incident and two successful ones
resolve it. You can change both numbers for each monitor. The start and end times
are those of the first failed and first successful check, so a duration is only
as precise as the check interval. [ADR 0003](docs/adr/0003-incidents-and-alerts.md)
covers the details.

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

- Checks run from one place, so a network problem near DeployWatch looks like an
  outage of the service. A failure between two checks goes unnoticed.
- If the worker stops, checks are missed rather than made up later. The UI shows
  a warning after 15 seconds.
- Check results are kept forever. There is no cleanup yet.

- The Docker images are for development and are not hardened for public hosting.
- Login attempts are not rate limited and the login cookie is allowed over plain
  HTTP, so ports are bound to `127.0.0.1` only.

## Documentation

- [Architecture](docs/architecture.md)
- [Threat model](docs/threat-model.md)
- [ADR 0001: architecture](docs/adr/0001-architecture.md)
- [ADR 0002: login and deletion](docs/adr/0002-login-and-deletion.md)
- [ADR 0003: incidents and alerts](docs/adr/0003-incidents-and-alerts.md)

## License

[MIT](LICENSE)
