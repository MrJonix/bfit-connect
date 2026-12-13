"""Einstellungen für BFIT-Connect (Prototyp, nicht für den Produktivbetrieb)."""
import os
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "nur-fuer-lokale-entwicklung")
DEBUG = os.environ.get("DEBUG", "False").lower() in ("1", "true", "yes")
ALLOWED_HOSTS = ["*"]  # Prototyp im lokalen Docker-Netz

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.gis",
    "django.contrib.postgres",
    "bestand",
    "suche",
    "weg",
    "uebernahme",
    "betreiber",
    "basisapp",  # Simulation der Basis-App (Testoberfläche für P1/P2)
    "axes",  # Sperre nach Fehlversuchen (P4); als letzte App laut axes-Doku
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # muss als letzte Middleware stehen (axes-Doku)
    "axes.middleware.AxesMiddleware",
]

# axes zuerst: blockiert gesperrte Anmeldungen, bevor das Passwort geprüft wird
AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]

ROOT_URLCONF = "bfit.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "bfit.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.contrib.gis.db.backends.postgis",
        "NAME": os.environ.get("POSTGRES_DB", "bfit"),
        "USER": os.environ.get("POSTGRES_USER", "bfit"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
        "HOST": os.environ.get("POSTGRES_HOST", "db"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "de-de"
TIME_ZONE = "Europe/Berlin"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Anmeldung (P4)
LOGIN_URL = "/betreiber/anmelden/"
LOGIN_REDIRECT_URL = "/betreiber/"
LOGOUT_REDIRECT_URL = "/betreiber/anmelden/"

# Sperre nach Fehlversuchen (django-axes, P4)
AXES_FAILURE_LIMIT = 6                      # ab dem 6. Fehlversuch gesperrt
AXES_LOCKOUT_PARAMETERS = ["username"]      # Sperre je Benutzername (unabhängig von der IP)
AXES_COOLOFF_TIME = timedelta(minutes=int(os.environ.get("AXES_SPERRE_MINUTEN", "30")))
AXES_RESET_ON_SUCCESS = True                # erfolgreiche Anmeldung setzt den Zähler zurück
AXES_LOCKOUT_TEMPLATE = "betreiber/gesperrt.html"
# W006 warnt, dass ohne IP ein Angreifer viele Benutzernamen durchprobieren kann; die Vorgabe (P4) ist
# ausdrücklich die Sperre je Benutzername, damit ein Konto auch bei wechselnder IP geschützt ist.
SILENCED_SYSTEM_CHECKS = ["axes.W006"]

# Benachrichtigungen (P4): im Prototyp nur auf der Konsole (docker compose logs app)
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
DEFAULT_FROM_EMAIL = "BFIT-Connect <noreply@bfit-connect.example>"

# Externer Routing-Dienst (P2, Health-Endpunkt)
GRAPHHOPPER_URL = os.environ.get("GRAPHHOPPER_URL", "http://graphhopper:8989").rstrip("/")

# Messergebnisse (im Container gemountet)
ERGEBNISSE_DIR = Path(os.environ.get("ERGEBNISSE_DIR", "/ergebnisse"))
