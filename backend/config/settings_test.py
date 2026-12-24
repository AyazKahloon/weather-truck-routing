"""Test settings: never touch real services or credentials, whatever backend/.env contains."""

from config.settings import *  # noqa: F403

SECRET_KEY = "test-secret-key"
DEBUG = False
STADIA_MAPS_API_KEY = "test-stadia-key"
UPSTASH_REDIS_URL = ""
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
