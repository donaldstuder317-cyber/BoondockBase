import logging

from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

logger = logging.getLogger(__name__)


@require_GET
@never_cache
def health(request):
    """GET /api/health/ -> 200 when PostgreSQL and Redis both answer, 503 when either does not.

    The reply names only "ok" or "error" for each part: never exception text, hostnames or addresses.
    """
    checks = {}
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        checks["database"] = "ok"
    except Exception:  # noqa: BLE001 - a health check must report failure, not crash
        logger.exception("Health check: database unavailable")
        checks["database"] = "error"
    try:
        cache.set("health:ping", 1, 10)
        checks["cache"] = "ok" if cache.get("health:ping") == 1 else "error"
    except Exception:  # noqa: BLE001
        logger.exception("Health check: cache unavailable")
        checks["cache"] = "error"

    healthy = all(value == "ok" for value in checks.values())
    return JsonResponse(
        {"status": "ok" if healthy else "error", **checks}, status=200 if healthy else 503
    )
