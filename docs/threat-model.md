# Threat model: outbound checks

DeployWatch sends requests to addresses that a user typed in. Without
safeguards, that user could reach services only the worker can see, such as the
database or a cloud provider's metadata endpoint. This is server-side request
forgery (SSRF).

## Safeguards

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

## Not covered

- Any public host and any port can be monitored. A public demo must also
  restrict monitors to an approved list of targets.
- There is no network-level egress firewall behind these checks.
- URLs may contain tokens in their query string. They are stored and shown to
  the administrator as entered.
- The number of monitors is not limited.
- Login attempts are not rate limited.
