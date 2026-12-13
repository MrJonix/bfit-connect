"""URL-Konfiguration von BFIT-Connect."""
from django.contrib import admin
from django.urls import include, path

from bestand.views import health

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health", health, name="health"),
    # Endpunkte der Prototypen
    path("api/suche", include("suche.urls")),         # P1 (ohne Schrägstrich: GET /api/suche)
    path("api/weg", include("weg.urls")),             # P2 (ohne Schrägstrich: GET /api/weg)
    path("api/uebernahme/", include("uebernahme.urls")),  # P3
    path("betreiber/", include("betreiber.urls")),        # P4 (Betreiberdialog, HTML)
    path("basis-app/", include("basisapp.urls")),         # Simulation der Basis-App (ruft P1/P2 auf)
]
