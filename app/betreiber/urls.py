"""URLs für P4 Betreiberdialog (SF-01–03, 05, 06). Präfix /betreiber/ kommt aus bfit/urls.py."""
from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "betreiber"

urlpatterns = [
    path("", views.uebersicht, name="uebersicht"),
    path("registrieren/", views.registrieren, name="registrieren"),
    path("registriert/", views.registriert, name="registriert"),
    path("anmelden/", auth_views.LoginView.as_view(template_name="betreiber/anmelden.html",
                                                   redirect_authenticated_user=True), name="anmelden"),
    path("abmelden/", auth_views.LogoutView.as_view(), name="abmelden"),  # nur POST (Django 5)
    path("restaurant/<int:restaurant_id>/", views.restaurant_bearbeiten, name="restaurant"),
    path("restaurant/<int:restaurant_id>/speisekarte/", views.speisekarte, name="speisekarte"),
    path("restaurant/<int:restaurant_id>/speisekarte/bestaetigen/", views.alle_bestaetigen, name="alle_bestaetigen"),
    path("restaurant/<int:restaurant_id>/gericht/<int:gericht_id>/", views.gericht_bearbeiten, name="gericht"),
    path("restaurant/<int:restaurant_id>/gericht/<int:gericht_id>/loeschen/", views.gericht_loeschen,
         name="gericht_loeschen"),
    path("restaurant/<int:restaurant_id>/gericht/<int:gericht_id>/bestaetigen/", views.gericht_bestaetigen,
         name="gericht_bestaetigen"),
]
