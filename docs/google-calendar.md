# Connecting Google Calendar

Kaizen syncs its planner's calendar with your Google Calendar, both ways:

- your Google events (from a month ago to a year ahead) appear in Kaizen, refreshed every
  5 minutes, or right away with the **sync** button or `google sync`;
- events you add in Kaizen are created in Google, and deleting a synced event in Kaizen
  deletes it in Google too.

Tasks aren't synced (Google keeps tasks in a separate product, Google Tasks).

Google only lets registered apps ask for calendar access, so there's a one-time setup
(about 10 minutes): you register Kaizen in your own Google Cloud project. It's free.

## 1. Register Kaizen with Google

1. Open **https://console.cloud.google.com** and sign in with the Google account whose
   calendar you want to sync.
2. **Create a project**: project picker (top left) → **New project** → name it `Kaizen`
   → **Create**, then select it.
3. **Turn on the Calendar API**: search the top bar for **Google Calendar API** → open
   it → **Enable**.
4. **Describe the app**: search for **Google Auth Platform** (older consoles call it
   *OAuth consent screen*) → **Get started**:
   - App name: `Kaizen`; support email: your address.
   - Audience: **External** (that's what personal Google accounts use).
   - Contact email: your address. Agree to the policy → **Create**.
5. **Allow yourself**: **Audience** → **Test users** → **Add users** → your Google
   address → **Save**. While the app is in *Testing*, only test users can connect.
6. **Ask for calendar access**: **Data access** → **Add or remove scopes** → find
   `https://www.googleapis.com/auth/calendar.events` (Google Calendar API, "View and
   edit events on all your calendars") → tick it → **Update** → **Save**.
7. **Create the credentials**: **Clients** → **Create client**:
   - Application type: **Web application**; name: `Kaizen`.
   - **Authorized redirect URIs** → add:
     - `http://127.0.0.1:8080/api/v1/google/callback` (Kaizen in Docker, `make up`)
     - `http://localhost:5173/api/v1/google/callback` (development, `make dev-*`)
   - **Create**. Copy the **Client ID** and the **Client secret** right away (Google
     may not show the secret again; you can always create a new one).

## 2. Give Kaizen the credentials

Put them in `deploy/.env` (copy `deploy/.env.example` if you haven't yet). This file is
git-ignored and never goes into an image, because the secret is a password:

```bash
KAIZEN_GOOGLE_CLIENT_ID=1234567890-abc.apps.googleusercontent.com
KAIZEN_GOOGLE_CLIENT_SECRET=GOCSPX-...
```

- **Docker**: `make up`, then open **http://127.0.0.1:8080**. Use `127.0.0.1`, not
  `localhost`: the sign-in is tied to the exact address you started it from.
- **Development**: also add the line below (in development the page runs on Vite's port
  5173), then `make dev-backend` reads `deploy/.env` by itself. Open
  **http://localhost:5173** (here `localhost`, matching the redirect URI).

  ```bash
  KAIZEN_GOOGLE_REDIRECT_URL=http://localhost:5173/api/v1/google/callback
  ```

## 3. Connect

Type `plans`, and in the calendar panel click **Connect Google Calendar**. Google asks
you to choose your account. While the app is unverified it warns "Google hasn't verified
this app": it's your own app, so **Continue**. Approve calendar access, and you're back
in Kaizen, which says *Google Calendar connected*. Events appear within a few seconds.
Synced events carry a small **G**.

`google` on the command line shows the status; `google sync` syncs right away.

### "Testing" means reconnecting every 7 days

For apps in *Testing*, Google expires the access after 7 days, and Kaizen then shows
"access was withdrawn: connect again". To avoid that, publish the app: **Audience** →
**Publish app** → confirm. You don't need Google's verification for your own use; you'll
just keep seeing the "unverified app" warning when connecting.

## Disconnecting

**disconnect** in the calendar panel: Kaizen revokes its access at Google and deletes the
saved key. Events that came from Google leave Kaizen (they stay in Google); events you
made in Kaizen stay in both. You can also remove access from Google's side at
**https://myaccount.google.com/permissions**.

## Troubleshooting

| You see | Why, and what to do |
|---|---|
| `Error 400: redirect_uri_mismatch` (on Google's page) | The redirect URI isn't registered exactly as Kaizen sends it. Check step 7, and `KAIZEN_GOOGLE_REDIRECT_URL` if you set it. |
| `Error 403: access_denied` (on Google's page) | Your address isn't a test user (step 5). |
| "Connecting Google Calendar failed" in Kaizen | Most often: the address you opened (`localhost` vs `127.0.0.1`) differs from the redirect URI's, or the sign-in took over 10 minutes. `make logs` shows the reason. |
| "Google Calendar isn't set up yet" | The id and secret aren't reaching the backend: check `deploy/.env`, then `make up` again. |
| "couldn't reach Google Calendar; will retry" | A network problem; it retries every 5 minutes. Nothing is lost: events added meanwhile are sent later. |

## What Kaizen can and can't do with the access

The access Kaizen asks for (`calendar.events`) covers **events** on your calendars:
view, create, change and delete. Kaizen itself only reads your main calendar's events,
creates the events you add, and deletes the ones you delete. It can't see your Google
password, email, contacts or anything else in your account.

The saved key (`google-token.json` in Kaizen's data folder, readable only by Kaizen) is
what grants that access, so treat the data folder and its backups as private. **Until
Kaizen has a login, anyone who can open Kaizen can also read and change your Google
Calendar through it**: keep it on `127.0.0.1` and Tailscale (see `SECURITY.md`).
