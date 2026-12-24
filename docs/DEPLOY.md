# Deploying: Railway (backend) and Vercel (frontend)

No Docker. Railway builds the backend natively from `backend/pyproject.toml` and `uv.lock`
(Railpack), and Vercel builds the frontend from `frontend/`. **You paste every secret into the
hosts' dashboards yourself.** Never put them in the repo or in a chat.

Order: Railway first (you need its URL), then Vercel, then go back to Railway once to allow the
Vercel URL.

## 1. Backend on Railway

1. Sign in at <https://railway.com> with GitHub. Click **New Project → Deploy from GitHub
   repo** and choose `AyazKahloon/weather-truck-routing`.
2. Open the new service, then **Settings**:
   - **Root Directory:** `backend`
   - **Config file:** Railway picks up `backend/railway.json` by itself. It sets the builder
     (Railpack), the start command and the health check:

     | Setting           | Value                                                                             |
     | ----------------- | --------------------------------------------------------------------------------- |
     | Builder           | Railpack (native Python 3.12 from `.python-version`, dependencies from `uv.lock`) |
     | Start command     | `gunicorn config.wsgi:application --config gunicorn.conf.py`                      |
     | Health check path | `/api/health/`                                                                    |

   - **Region:** pick the region closest to your Upstash database. In the Upstash console,
     **spotter-db → Details** shows its region; for example, Upstash `us-east-1` (N. Virginia)
     pairs with Railway's **US East (Virginia)**.
   - **Serverless / App Sleeping:** leave it **off**, so the backend never sleeps.
3. **Networking → Generate Domain.** You get a URL like
   `https://weather-truck-routing-production.up.railway.app`.
4. **Variables:** add these, typing the values yourself:

   | Name                   | Value                                                                                                  |
   | ---------------------- | ------------------------------------------------------------------------------------------------------ |
   | `DJANGO_SECRET_KEY`    | a long random string; generate one with `python -c "import secrets; print(secrets.token_urlsafe(50))"` |
   | `STADIA_MAPS_API_KEY`  | your Stadia key                                                                                        |
   | `UPSTASH_REDIS_URL`    | the **TCP** URL from Upstash (`rediss://default:…@…upstash.io:6379`), not the REST URL                 |
   | `ALLOWED_HOSTS`        | `<your-app>.up.railway.app,healthcheck.railway.app` (Railway's health check uses the second host)      |
   | `CORS_ALLOWED_ORIGINS` | `http://localhost:5173` for now; you replace it in step 3                                              |
   | `NUM_PROXIES`          | `1` (the client IP is the last hop Railway's proxy adds; used by the rate limits)                      |
   | `DJANGO_DEBUG`         | `false`                                                                                                |

5. Wait for the deploy to turn green, then open `https://<your-app>.up.railway.app/api/health/`.
   It should answer `{"status": "ok"}`.

## 2. Frontend on Vercel

1. Sign in at <https://vercel.com> with GitHub. Click **Add New → Project** and import
   `AyazKahloon/weather-truck-routing`.
2. **Root Directory:** `frontend`. Vercel reads `frontend/vercel.json`:

   | Setting          | Value                                                          |
   | ---------------- | -------------------------------------------------------------- |
   | Framework        | Vite                                                           |
   | Install command  | `pnpm install --frozen-lockfile`                               |
   | Build command    | `pnpm build`                                                   |
   | Output directory | `dist`                                                         |
   | Rewrites         | every path → `/index.html`, so shared trip links open directly |

3. **Environment Variables:** `VITE_API_BASE_URL` = `https://<your-app>.up.railway.app` (no
   trailing slash). This one is not a secret; it ends up in the browser bundle.
4. Click **Deploy**. You get a URL like `https://weather-truck-routing.vercel.app`.

## 3. Allow the frontend in the backend

In Railway, change the variable `CORS_ALLOWED_ORIGINS` to your Vercel URL, for example
`https://weather-truck-routing.vercel.app` (no trailing slash; separate several with commas).
Railway redeploys by itself.

## 4. Keep it awake and watched (free)

Railway does not sleep a service with App Sleeping off. To be told when it is down:

1. Create a free account at <https://uptimerobot.com>.
2. **New monitor → HTTP(s)**, URL `https://<your-app>.up.railway.app/api/health/`, interval
   5 minutes, with alerts to your email.

## 5. Tell Claude both URLs

Claude then smoke-tests the live app: the health check, Dallas → Denver, Los Angeles → New York,
one scenario and the heatmap. It also checks the site in a fresh browser and at phone size.

## Costs to know

- **Railway:** the trial credit runs out, and the Hobby plan is about $5 a month, which is enough
  for this app.
- **Vercel Hobby, Upstash free tier, Stadia free tier, Open-Meteo:** free at this traffic level.
  The daily caps in the backend (`ROUTING_DAILY_CAP=300`, `GEOCODE_DAILY_CAP=2000`) keep Stadia
  usage inside its free tier.
