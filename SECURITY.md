# Security

Kaizen will hold personal data (health, plans, home devices) and control hardware, so it's
built to be secure from the start, and every change keeps it that way. This file is the
plan: what's protected today, what isn't yet, and what must happen before Kaizen is
reachable by anyone but you.

## What we protect against

| Threat | Example |
|---|---|
| Strangers reaching the app | Someone on the same Wi-Fi, or the internet once it's on a server |
| Malicious websites | A page you visit silently calling Kaizen through your browser (CSRF) |
| Injected code | A bug that lets text run as a script in the page (XSS) |
| Vulnerable dependencies | A library or base image with a known security hole |
| Leaked secrets | A password or API key committed to git |
| Rogue devices | A device on the network publishing fake sensor data or commands over MQTT |
| Stolen Google access | Someone using Kaizen's saved Google key, or tricking Kaizen into linking their account |

## Protections in place

**Network**
- Every service listens on `127.0.0.1` by default; only the backend is published, and only
  on loopback (`deploy/compose.yaml`). The ML service has no published port at all.
- Remote access is planned through Tailscale (an encrypted private network), never an open
  port.

**Backend** (`backend/internal/httpapi/`)
- Strict browser security headers on every response (`security.go`): a Content Security
  Policy (only this server's own scripts may run, and requests may only go back to it),
  no framing, no referrer leaks, unused browser features (camera, microphone...) disabled,
  API responses never cached.
- CSRF protection: state-changing requests from other websites are rejected (Go's
  `http.CrossOriginProtection`), and the API only accepts `Content-Type: application/json`,
  which other sites can't send without permission.
- Strict input handling: request bodies are size-limited, unknown JSON fields are
  rejected, every input is validated against the contract in `api/http/backend.yaml`.
- Timeouts and header-size limits against slow or oversized requests.
- Personal data (the planner) is saved to a file only its owner can read (mode 600) in a
  private folder (700), written atomically so a crash can't corrupt it. Ids are random
  and unguessable. Server errors are logged in full but never sent to the client.
- Personal data never enters git (`backend/data/` is ignored) or an image build
  (`.dockerignore`); in Docker it lives only in the `kaizen-data` volume.

**Google Calendar** (`backend/internal/google/`, `docs/google-calendar.md`)
- Kaizen asks only for `calendar.events` (events on your calendars), nothing else in your
  Google account; if that box is unticked on Google's page, the grant is revoked, not kept.
- Signing in uses OAuth 2.0 with PKCE (a stolen code is useless without Kaizen's
  one-time secret) and a one-time `state` that must match both Kaizen's memory and an
  HttpOnly cookie in your browser, so no other site or browser can complete a sign-in
  or link a different account. Each sign-in expires after 10 minutes.
- The saved key (`google-token.json`) is private (mode 600) in the data folder, never
  logged or sent to the web app; disconnecting revokes it at Google and deletes it.
- The client secret lives only in `deploy/.env` (git-ignored, kept out of images).
- Everything read from Google is treated as untrusted input: sizes are capped, titles
  cleaned, dates validated, and requests to Google time out.

**Web app**
- Svelte escapes all text it displays, so data can't turn into HTML. Never use `{@html}`
  with data that didn't come from this repository.
- All backend calls go through one module (`web/src/lib/api/client.ts`).

**Containers** (`deploy/compose.yaml`)
- Every container runs as a non-root user, with a read-only filesystem, all Linux
  capabilities dropped and privilege escalation disabled. The backend image is distroless:
  no shell, no package manager.
- Logs are capped, so a flood of requests can't fill the disk.

**Supply chain**
- Exact dependency versions are pinned in committed lockfiles; base images are pinned to
  patch releases.
- CI scans Go, npm and Python dependencies for known vulnerabilities on every push and
  weekly (`make audit` does the same locally). Dependabot opens pull requests for updates.
- CI runs with a read-only token.
- Secrets live in `.env` files, which git ignores, and are never sent into image builds
  (`.dockerignore`).

## Known gaps (to close before Kaizen leaves localhost)

1. **No login yet.** Anyone who can reach the backend can read and change your planner,
   **and, once connected, your Google Calendar through it**. Until authentication exists,
   keep `KAIZEN_BIND=127.0.0.1` and reach it only through Tailscale.
2. **No HTTPS of its own.** Use `tailscale serve` (HTTPS within your private network)
   rather than plain HTTP across a network.
3. **MQTT is anonymous.** Before any real device connects: per-device passwords, ACLs
   (each device may only use its own topics) and TLS. See
   `deploy/mosquitto/mosquitto.conf`.
4. **No rate limiting** of login attempts or commands. Comes with authentication.
5. **Data at rest isn't encrypted.** The planner file is private to its owner, but anyone
   with root on the machine (or the disk) can read it. Use full-disk encryption on the
   laptop and server, and keep backups private.

## Checklist for every change

- New endpoint: described in the contract first, input validated (types, lengths, sizes),
  bad input tested, nothing secret in error messages.
- Anything that changes data uses POST/PUT/DELETE, never GET.
- New dependency: really needed, well maintained, pinned, and `make audit` stays clean.
- No secrets, personal data or real device credentials in the repository, logs or tests.
- Containers stay non-root and read-only; services stay on localhost unless there's a
  reason.

## GitHub settings worth enabling

In the repository's **Settings → Code security**: Dependabot alerts and security updates,
secret scanning with push protection (blocks pushes that contain a key), and private
vulnerability reporting.

## Reporting a problem

Found a vulnerability? Please report it privately through the repository's **Security →
Report a vulnerability** (private vulnerability reporting), not in a public issue.
