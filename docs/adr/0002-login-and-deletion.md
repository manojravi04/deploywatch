# ADR 0002: Single administrator and permanent deletion

**Status:** accepted, December 2026. Implemented in Phase 1.

## Login

There is one administrator, whose password comes from the `ADMIN_PASSWORD`
environment variable. A successful login sets a signed cookie
(Starlette's `SessionMiddleware`) that lasts seven days. There is no `users`
table, because it would hold one row and add password storage to maintain.

- Every monitor endpoint requires login, including reads.
- The cookie is `HttpOnly` and `SameSite=Strict`. Browsers do not attach it to
  requests from other sites, which is the protection against CSRF.
- Sessions are not stored on the server. Logging out clears the browser's
  cookie, but a stolen copy stays valid until it expires. Changing
  `SESSION_SECRET` ends every session at once.

Supporting several users would need a `users` table, an owner on each monitor
and ownership checks on every query.

## Deletion

Deleting a monitor is permanent and will also remove its checks and incidents
once those exist. Pausing keeps everything. Soft deletion was rejected because
every query would have to remember to filter deleted rows, and pausing already
covers the need to keep history.
