# ADR 0004: Webhooks, cleanup and the public status page

**Status:** accepted, December 2026.

## Webhooks

**Alerts double as the delivery queue.** An alert is saved in the same
transaction as its incident, already marked for delivery. The worker sends it
afterwards, so a slow or failing receiver cannot delay or undo an incident.

**Delivery is at least once.** The next retry is scheduled before each request is
sent. If the worker crashes in between, the alert is sent again rather than lost.
Receivers can drop repeats using the `Idempotency-Key` header, which stays the
same across retries.

**Retries end.** There are six attempts, with waits that double from 30 seconds,
spread over about 15 minutes. After that the alert is marked as failed, and the
app says so next to the alert. A recovery is held back until the outage alert of
the same incident was delivered or has failed.

**The URL is configuration, not user input.** It comes from an environment
variable, is never logged, and is subject to the same private-address rules as
monitors. Only alerts created while it is set are sent.

## Cleanup

The worker deletes check results older than `RETENTION_DAYS` (30 by default) when
it starts and then every hour, in batches. It keeps the two checks that confirmed
each incident and the latest check of each monitor. Incidents are kept.

## Status page

`/status` needs no login. A monitor appears there only if it was explicitly made
public. The page shows names, states, check counts and incident times. It never
shows URLs, HTTP statuses or error types, which could help an attacker. Responses
are cached for 10 seconds, so that many visitors do not mean many queries.
