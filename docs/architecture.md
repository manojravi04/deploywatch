# Architecture

Parts marked *planned* do not exist yet.

```text
Browser (React, TypeScript, Tailwind)
   |  /api/* through a same-origin proxy
   v
FastAPI service <----> PostgreSQL <----> Worker (planned, Phase 2)
                                            |
                                            v
                                  HTTP(S) checks to permitted targets
```

The API and the worker will share one Python codebase and run as separate
processes. They will communicate only through PostgreSQL, so either can restart
without losing the other's work.

## Health endpoints

| Endpoint | Answers | Does not answer |
|---|---|---|
| `/api/v1/health/live` | Is the API process running? | Database state |
| `/api/v1/health/ready` | Can the API query PostgreSQL? | Worker state |

They are separate so that a database outage does not look like a crashed API,
which would cause a process supervisor to restart it for no benefit.

See [ADR 0001](adr/0001-architecture.md) for the reasoning behind the design.
