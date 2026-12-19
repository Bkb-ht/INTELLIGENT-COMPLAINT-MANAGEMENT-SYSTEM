"""Health check endpoint for load balancers, Docker, and uptime monitoring."""

from django.db import connection
from django.http import JsonResponse


def health_check_view(request):
    db_ok = True
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        db_ok = False

    status_code = 200 if db_ok else 503
    return JsonResponse(
        {
            "status": "ok" if db_ok else "degraded",
            "database": "connected" if db_ok else "unavailable",
        },
        status=status_code,
    )
