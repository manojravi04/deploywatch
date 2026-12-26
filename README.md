# DeployWatch

[![CI](https://github.com/manojravi04/deploywatch/actions/workflows/ci.yml/badge.svg)](https://github.com/manojravi04/deploywatch/actions/workflows/ci.yml)

DeployWatch checks HTTP services on a schedule, records whether they respond and
how quickly, and opens an incident when one keeps failing.

**Status:** the core features work, and there is no public deployment. You can
manage monitors, have them checked on a schedule, and follow their availability,
response times, incidents and in-app alerts on a dashboard. Alerts are not sent
by email or webhook.

![Monitor page with a response time chart and shaded failure periods](docs/screenshots/monitor.png)

<details>
<summary>More screenshots</summary>

![Overview page](docs/screenshots/overview.png)

![Incident list](docs/screenshots/incidents.png)

</details>

The screenshots show real checks of the included demo services.

## Run the demo

You need Docker Desktop (on Windows, with the WSL 2 backend).

```powershell
copy .env.example .env
docker compose -f docker-compose.demo.yml up --build --wait
```

On macOS or Linux, use `cp` instead of `copy`.

Open http://localhost:8080 and log in with `ADMIN_PASSWORD` from your `.env`
file. Two demo monitors are already there. One of them fails for the first two
minutes of every ten, so an incident soon appears without you doing anything.

To stop the demo and delete its data, run
`docker compose -f docker-compose.demo.yml down -v`.

## Develop

```powershell
copy .env.example .env
docker compose up --build --wait
```

- UI: http://localhost:5173
- API docs: http://localhost:8000/api/docs

To have code changes sync into the containers, run `docker compose watch`.
To stop, run `docker compose down`. Your data is kept in a Docker volume.

This stack starts without monitors, and its demo service can be broken on
purpose. Add a monitor for `http://demo:9000/` with a 30-second interval, then
switch the service's behavior. The monitor changes at its next check, and an
incident opens or resolves after two checks in a row agree:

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

## What availability means

Availability is the share of checks that succeeded in the selected period:
up ÷ (up + down). Checks that were refused are left out. It is based on samples,
so it is not the same as uptime: a failure between two checks goes unnoticed.
The dashboard always shows the number of checks, and gives no percentage for
fewer than 10.

The chart shows the median response time of the checks that got a response. A
gap in the line means that no response was measured in that period.

## Tests and checks

GitHub Actions runs all of these on every pull request. With the development
stack running:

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

The browser tests run the production images in their own copy of the stack, so
they do not touch your monitors. They take a little over a minute after the images are built, because
one of them waits for a real outage to be detected and resolved.

```powershell
docker compose -f docker-compose.e2e.yml build
docker compose -f docker-compose.e2e.yml run --rm e2e
docker compose -f docker-compose.e2e.yml down -v
```

Run the last command even if a test fails, so that the next run starts with an
empty database.

## Stack

Python 3.14, FastAPI, SQLAlchemy, Alembic, PostgreSQL 18, React, TypeScript, Vite,
Tailwind CSS, Recharts, Caddy, Playwright, Docker Compose and GitHub Actions. Lockfiles record the exact package versions.

## Limitations

- Checks run from one place, so a network problem near DeployWatch looks like an
  outage of the service. A failure between two checks goes unnoticed.
- If the worker stops, checks are missed rather than made up later. The UI shows
  a warning after 15 seconds.
- Check results are kept forever. There is no cleanup yet.

- Both stacks listen on `127.0.0.1` only. Before hosting it publicly, put it
  behind HTTPS, set `COOKIE_SECURE=true` and choose new secrets. With that
  setting, the app refuses to start with the example ones.

## Documentation

- [Architecture](docs/architecture.md)
- [Threat model](docs/threat-model.md)
- [ADR 0001: architecture](docs/adr/0001-architecture.md)
- [ADR 0002: login and deletion](docs/adr/0002-login-and-deletion.md)
- [ADR 0003: incidents and alerts](docs/adr/0003-incidents-and-alerts.md)

## License

[MIT](LICENSE)
