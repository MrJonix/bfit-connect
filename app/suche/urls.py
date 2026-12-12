"""URLs für P1 Suche (SF-07). Präfix api/suche/ kommt aus bfit/urls.py."""
from django.urls import path

from . import views

app_name = "suche"

urlpatterns = [
    path("", views.suche, name="suche"),
]
