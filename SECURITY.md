# Security

Kaizen holds personal health and schedule data for **one person**. It is designed to run on
a machine you control and to be reached only over your private Tailscale network.

## Threat model

| In scope | How it is handled |
|---|---|
| Someone on the internet finding the app | The app binds to `127.0.0.1`. Docker publishes `127.0.0.1:8000` only. Nothing listens on a public interface. |
| Another device on your LAN or tailnet | Login required for every page except `/login`, `/healthz` and PWA files. Single user, argon2id password hash. |
| Password guessing | Throttled per client (5 failures / 15 min) and globally (30 / 15 min). Minimum length 12. Same timing for unknown users. |
| Stolen session cookie | Random 256-bit token, `HttpOnly`, `Secure`, `SameSite=Lax`, `__Host-` prefix. Only an HMAC of it (keyed with `KAIZEN_SECRET_KEY`) is stored, so a leaked database can't be used to forge or match cookies. Idle expiry 30 days, absolute 90 days. Revoke any device on `/account`. Changing the password or rotating the secret key signs out every device. |
| Data left on a lost phone | The service worker caches only versioned static assets (CSS, JS, fonts, icons). Pages and personal data are never cached; offline you get a "link lost" screen. |
| Cross-site request forgery | Per-session synchronizer token on every POST (form field or `X-CSRF-Token` header for HTMX), plus `Origin`/`Referer` check. Login form uses a double-submit token. |
| Cross-site scripting | Jinja2 autoescaping everywhere. Strict CSP: `script-src 'self'`, `style-src 'self'`, no inline scripts or styles, no `eval`. `frame-ancestors 'none'`. |
| DNS rebinding against localhost | `Host` header allow-list (`KAIZEN_ALLOWED_HOSTS`). |
| Malformed or hostile input | All input validated by typed schemas with bounds. ORM queries only, no SQL built from strings. |
| Secrets in git | Secrets live in `.env` (git-ignored, created with mode 600). `.env.example` has placeholders only. |

**Out of scope:** an attacker with shell or root on the host, or with your unlocked phone.
Your data is only as safe as that machine. The SQLite file is not encrypted at rest; use
full-disk encryption on the host.

## Deploying safely

1. **Generate a real secret:** `python -c "import secrets; print(secrets.token_urlsafe(48))"` →
   `KAIZEN_SECRET_KEY` in `.env`. Never reuse the example value.
2. **Keep the bind address on loopback.** Do not change `KAIZEN_HOST` or the compose port
   mapping to `0.0.0.0`.
3. **Expose it to your tailnet with HTTPS** using Tailscale Serve (not Funnel):
   ```bash
   tailscale serve --bg 8000
   ```
   This gives `https://<machine>.<tailnet>.ts.net` with a valid certificate. HTTPS is
   required for `Secure` cookies and for installing the PWA. **Never use `tailscale funnel`.**
   It would put the app on the public internet.
4. **Set `KAIZEN_ALLOWED_HOSTS`** to `localhost,127.0.0.1,<machine>.<tailnet>.ts.net`.
5. **Restrict access with Tailscale ACLs** to your own devices if your tailnet is shared.
6. **Create the user from the server shell:** `kaizen user create <name>` (in Docker:
   `docker compose exec kaizen kaizen user create <name>`). There is no web sign-up.
7. **Back up** the database: `kaizen backup` (in Docker:
   `docker compose exec kaizen kaizen backup /data/backups/kaizen.db`) makes a consistent
   copy while the app runs. Backups contain all your data; store them encrypted.
8. Keep `KAIZEN_COOKIE_SECURE=true`. Only set it to `false` for throwaway plain-HTTP testing.

## Known limits

- Login throttling is in memory: it resets on restart and, behind `tailscale serve`, every
  request appears to come from the same address, so the per-client and global limits behave
  alike. This is fine for one user on a private network. Don't rely on it for public exposure.
- There is no 2FA. The tailnet (device-bound identity) is the second factor.

## Container hardening

The image runs as an unprivileged user with a read-only root filesystem, all Linux
capabilities dropped and `no-new-privileges`. Only `/data` (volume) and `/tmp` (tmpfs) are
writable.

## Future phases

- **AI assistant (Phase 3):** the LLM API key will live in `.env`. Tools will call the
  same validated service functions as the web UI. Destructive tools will require confirmation.
- **Wall display (Phase 4):** uses a labelled, separately revocable device session.

## Reporting

This is a personal project. If you find a problem, open a private issue or contact the owner.
