"""Gemeinsame Endpunkte (nur Health-Check; Prototyp-Endpunkte liegen in den Apps)."""
import urllib.error
import urllib.request

from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from django.views.decorators.http import require_GET

GRAPHHOPPER_TIMEOUT_S = 1.0


def _db_pruefen():
    """Liefert (status, postgis_version)."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT postgis_lib_version()")
            return "ok", cursor.fetchone()[0]
    except Exception:
        return "fehler", None


def _graphhopper_pruefen():
    url = f"{settings.GRAPHHOPPER_URL}/health"
    try:
        with urllib.request.urlopen(url, timeout=GRAPHHOPPER_TIMEOUT_S) as antwort:
            return "ok" if antwort.status == 200 else "fehler"
    except (urllib.error.URLError, TimeoutError, OSError):
        return "fehler"


@require_GET
def health(request):
    db, postgis_version = _db_pruefen()
    graphhopper = _graphhopper_pruefen()
    status = 200 if db == "ok" and graphhopper == "ok" else 503
    return JsonResponse(
        {"db": db, "postgis_version": postgis_version, "graphhopper": graphhopper},
        status=status,
    )
