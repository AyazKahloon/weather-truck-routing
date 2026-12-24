# Deploying for free: Vercel (backend and frontend) + Upstash

**Live now:** frontend <https://weather-truck-routing-pied.vercel.app>, backend <https://weather-truck-routing-api-gamma.vercel.app>. Both Vercel projects are connected to the
GitHub repo, so every push to `main` redeploys them. The steps below are how they were set up,
for reference or for a fresh copy.

Everything runs on free tiers. No credit card is needed and nothing is billed:

- **Backend:** a Vercel project with root `backend/`. Vercel's Python runtime serves Django as
  one function (1 vCPU, 2 GB on the free Hobby plan).
- **Frontend:** a second Vercel project with root `frontend/`.
- **Cache:** your Upstash Redis database `spotter-db`. On Vercel it is **required**, not
  optional (see below).

No Docker. **You paste every secret into the dashboards yourself.** Never put them in the repo or
in a chat.

Order: Upstash URL first, then the backend (you need its URL), then the frontend, then go back to
the backend once to allow the frontend's URL.

## Why the cache is required on Vercel

Vercel runs the backend as short-lived instances that do not share memory, and any request can
land on a different one. The heatmap looks up its plan by id, and the daily caps and rate limits
count requests; all of that must live in Redis. The backend therefore **refuses to start on
Vercel without `UPSTASH_REDIS_URL`**, with a clear message, rather than failing at random later.

## 1. Get the Upstash URL

In the Upstash console open **spotter-db**:

- Under **Connect**, choose the **TCP** tab (also shown as `redis-cli`). Copy the URL that starts
  with `rediss://default:` and ends in `:6379`. Do **not** use the REST URL or the REST token.
- Note the database's **region**. Vercel's free plan runs functions in Washington, D.C.
  (`iad1`), so `us-east-1` is the closest match. Another region works too, just with a few
  milliseconds more per cache call.

## 2. Backend on Vercel

1. Sign in at <https://vercel.com> with GitHub. Click **Add New → Project** and import
   `AyazKahloon/weather-truck-routing`.
2. **Project Name:** for example `weather-truck-routing-api`. **Root Directory:** `backend`.
   Vercel detects **Django** (from `backend/vercel.json`) and installs the dependencies from
   `uv.lock`. Leave the build and install commands empty.
3. **Environment Variables**, typing the values yourself:

   | Name                   | Value                                                                                                  |
   | ---------------------- | ------------------------------------------------------------------------------------------------------ |
   | `DJANGO_SECRET_KEY`    | a long random string; generate one with `python -c "import secrets; print(secrets.token_urlsafe(50))"` |
   | `STADIA_MAPS_API_KEY`  | your Stadia key                                                                                        |
   | `UPSTASH_REDIS_URL`    | the **TCP** URL from step 1 (`rediss://default:…@…upstash.io:6379`)                                    |
   | `ALLOWED_HOSTS`        | `weather-truck-routing-api.vercel.app` (your project's domain; you can fix it after the first deploy)  |
   | `CORS_ALLOWED_ORIGINS` | `http://localhost:5173` for now; you replace it in step 4                                              |
   | `NUM_PROXIES`          | `1` (Vercel's edge sets the client IP; the rate limits use it)                                         |
   | `DJANGO_DEBUG`         | `false`                                                                                                |

4. Click **Deploy**. When it is done, open **Settings → Domains** to see the domain, for
   example `https://weather-truck-routing-api.vercel.app`. If it differs from `ALLOWED_HOSTS`,
   correct the variable and **redeploy** (Deployments → ⋯ → Redeploy); Vercel applies changed
   variables only to new deployments.
5. Open `https://<backend-domain>/api/health/`. It should answer `{"status": "ok"}`.

## 3. Frontend on Vercel

1. **Add New → Project** again and import the same repository a second time.
2. **Project Name:** for example `weather-truck-routing`. **Root Directory:** `frontend`. Vercel
   reads `frontend/vercel.json`:

   | Setting          | Value                                                          |
   | ---------------- | -------------------------------------------------------------- |
   | Framework        | Vite                                                           |
   | Install command  | `pnpm install --frozen-lockfile`                               |
   | Build command    | `pnpm build`                                                   |
   | Output directory | `dist`                                                         |
   | Rewrites         | every path → `/index.html`, so shared trip links open directly |

3. **Environment Variables:** `VITE_API_BASE_URL` = `https://<backend-domain>` (no trailing
   slash). This one is not a secret; it ends up in the browser bundle.
4. Click **Deploy**. You get a URL like `https://weather-truck-routing.vercel.app`.

## 4. Allow the frontend in the backend

In the **backend** project, set `CORS_ALLOWED_ORIGINS` to the frontend URL, for example
`https://weather-truck-routing.vercel.app` (no trailing slash; separate several with commas).
Then redeploy the backend so the new value takes effect.

## 5. Tell Claude both URLs

Claude then smoke-tests the live app: the health check, Dallas → Denver, Los Angeles → New York,
one scenario, the departure advisor and the heatmap. It also checks the site in a fresh browser
and at phone size.

## What to expect from the free setup

- **Cold starts:** after a few idle minutes the first request starts a new backend instance and
  takes a second or two longer. Nothing sleeps for long, and no keep-alive pinger is needed.
- **Time limit:** each request may run up to 120 s (`backend/vercel.json`). The slowest real case,
  Los Angeles → New York every 10 miles, took about 15 s.
- **Shared cloud IPs:** Open-Meteo counts its free limits per IP address, and Vercel's outgoing
  addresses are shared with other projects. If Open-Meteo says it is busy, the app shows "try
  again in a minute", as it does for our own limits.
- **Upstash free tier:** a new trip reads and writes the cache once per weather location and
  plan; repeats are served from it. Check the **Usage** tab in Upstash now and then.
- **Stadia free tier:** the backend's daily caps (`ROUTING_DAILY_CAP=300`,
  `GEOCODE_DAILY_CAP=2000`) keep usage inside it.
- **Vercel Hobby** is for personal, non-commercial projects, which this assessment is.

## Optional: an always-on server instead

`backend/railway.json` and `backend/gunicorn.conf.py` are still there for a host that runs a
long-lived server, such as Railway (about $5 a month). Gunicorn runs several worker processes
that do not share memory either, so `UPSTASH_REDIS_URL` is needed there too. The free Vercel
setup above does not use either file.
