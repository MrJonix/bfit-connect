"""URLs für P2 Weg (SF-08). Präfix api/weg kommt aus bfit/urls.py → GET /api/weg."""
from django.urls import path

from . import views

app_name = "weg"

urlpatterns = [
    path("", views.weg, name="weg"),
]
