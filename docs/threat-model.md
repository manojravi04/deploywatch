# Threat model

## Outbound checks

DeployWatch sends requests to addresses that a user typed in. Without
safeguards, that user could reach services only the worker can see, such as the
database or a cloud provider's metadata endpoint. This is server-side request
forgery (SSRF).

| Risk | Safeguard |
|---|---|
| URL points to a private address | Every address the host resolves to must be public, or no connection is made. This covers private, loopback, link-local, shared (CGNAT) and multicast ranges, and IPv4 addresses embedded in IPv6. |
| DNS answer changes after the check (DNS rebinding) | The host is looked up once, and the connection goes to the address that was checked. |
| A public site redirects to a private address | Redirects are never followed. A redirect is recorded as the response. |
| Huge or endless responses | The body is never read, and one deadline covers the whole request. |
| Leaked credentials | URLs containing a username or password are rejected. Checks send no cookies or authorization headers. Logs identify monitors by ID, not URL. |
| Too many requests | Intervals are at least 30 seconds, and a worker runs at most 10 checks at once. |

`ALLOWED_PRIVATE_HOSTS` lists exact host names that skip the address check. The
Compose setup uses it for the demo service only. Anyone who controls DNS for a
listed name controls where those checks go.

## Login and web access

| Risk | Safeguard |
|---|---|
| Password guessing | Each client address gets 5 attempts per 5 minutes, counted before the password is checked. |
| Requests forged by other sites (CSRF) | The login cookie is `SameSite=Strict`, and there are no cross-origin (CORS) permissions. |
| Script injection | React escapes all values, and a content security policy allows only the app's own scripts. The login cookie is not readable by scripts. |
| Example secrets used in public | With `COOKIE_SECURE=true`, the app refuses to start with them. |
| A compromised container | In the production setup, everything except the database runs without root, extra privileges or a writable file system. |

## Public status page

It shows only monitors that were made public, without URLs or error details.
Responses are cached for 10 seconds, which limits the load visitors can cause.

## Webhook

The URL comes from the environment and is not logged. Requests are not signed, so
a receiver should use a secret, hard-to-guess URL.

## Not covered

- Any public host and any port can be monitored. A public demo must also
  restrict monitors to an approved list of targets.
- There is no network-level egress firewall behind these checks.
- URLs may contain tokens in their query string. They are stored and shown to
  the administrator as entered.
- The number of monitors is not limited.
- Login attempts are counted in the API's memory, so a restart resets them. An
  attacker with many addresses gets five attempts from each.
- There is no HTTPS in the included setups. Public hosting must add it.
- The interactive API docs load their scripts from a public CDN and are not
  covered by the content security policy.
