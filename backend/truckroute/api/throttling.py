"""Per-IP rate limits (Spec §9), counted in the shared cache. Rates live in settings."""

from rest_framework.request import Request
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView


class _PerIpThrottle(SimpleRateThrottle):
    """The app has no user accounts, so every caller is identified by IP address."""

    def get_cache_key(self, request: Request, view: APIView) -> str:
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class PlanThrottle(_PerIpThrottle):
    scope = "plan"


class SuggestThrottle(_PerIpThrottle):
    scope = "suggest"
