"""Migrationen laufen durch, PostGIS ist aktiv."""
import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor


@pytest.mark.django_db
def test_postgis_extension_aktiv():
    with connection.cursor() as cursor:
        cursor.execute("SELECT extversion FROM pg_extension WHERE extname = 'postgis'")
        zeile = cursor.fetchone()
    assert zeile is not None, "PostGIS-Extension fehlt"


@pytest.mark.django_db
def test_keine_offenen_migrationen():
    executor = MigrationExecutor(connection)
    plan = executor.migration_plan(executor.loader.graph.leaf_nodes())
    assert plan == [], f"Nicht angewendete Migrationen: {plan}"


@pytest.mark.django_db
def test_models_passen_zu_migrationen():
    from django.core.management import call_command

    # schlägt fehl, wenn Model-Änderungen ohne Migration vorliegen
    call_command("makemigrations", "--check", "--dry-run", verbosity=0)
