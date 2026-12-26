# ADR 0003: How incidents open, resolve and alert

**Status:** accepted, December 2026. Implemented in Phase 3.

## Decisions

**An incident opens after N failures in a row and resolves after M successes in
a row.** Both default to 2 and are set per monitor. While an incident is open,
further failures change nothing.

**The decision is made from stored results, not counters.** After each result,
the worker reads the latest N (or M) results in order of check time and compares
them. This costs one small indexed query per check. In return, restarting the
worker loses nothing, and a result that arrives late is judged by when its check
ran.

**One transaction covers the result, the incident and the alert.** The monitor's
row is locked meanwhile, so results of the same monitor take turns. Two database
constraints back this up: at most one open incident per monitor, and at most one
alert of each kind per incident.

**Times come from the first check of the streak.** `opened_at` is the first
failed check that counted, and `resolved_at` is the first successful one, rather
than the checks that confirmed them. The actual outage began some time between
the last good check and `opened_at`, so durations are only as precise as the
check interval.

**"Not checked" results are ignored.** No request was sent, so they say nothing
about the service. They neither open nor resolve an incident, and they do not
interrupt a streak.

**Pausing, resuming, or changing the URL or expected statuses restarts the
count.** Otherwise one failure before a month-long pause and one after it would
look like a month-long outage. An incident that is already open stays open until
new checks succeed.

**Alerts are shown in the app only.** Each is a row in `alerts` with a read
time. Email or webhook delivery can be added later as a process that reads this
table, without changing how incidents work. Delivery columns such as attempt
counts are left out until something uses them.

## Known limits

- If the worker is down between two failures, they still count as consecutive.
  The gap is visible in the check history.
- `check_results` rows that opened or resolved an incident cannot be deleted
  while the incident exists. A future cleanup job must skip them.
