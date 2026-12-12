from django.apps import AppConfig


class BestandConfig(AppConfig):
    """Gemeinsamer Datenbestand (Fachklassenmodell) für alle Prototypen."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "bestand"
    verbose_name = "Bestand"
