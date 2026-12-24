"""Gunicorn settings for an optional always-on host such as Railway (the free deploy is Vercel).

Threaded WSGI workers, not uvicorn/ASGI workers: the DRF views are synchronous wrappers around
the async use cases, and under ASGI Django runs every synchronous view on one shared thread per
worker, so a slow cross-country plan would block every other request. With gthread each request
gets its own thread and its own event loop (async_to_sync), so plans run side by side.
"""

import os

bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"
workers = int(os.environ.get("WEB_CONCURRENCY", "2"))
worker_class = "gthread"
threads = int(os.environ.get("GUNICORN_THREADS", "8"))
# A cross-country plan with detour routing can take ~30 s when Stadia is slow; leave headroom.
timeout = 90
graceful_timeout = 30
keepalive = 5
accesslog = "-"
errorlog = "-"
# Never log query strings: Stadia's key is never in our URLs, but keep request logs minimal.
access_log_format = '%(h)s "%(m)s %(U)s" %(s)s %(b)s %(M)sms'
