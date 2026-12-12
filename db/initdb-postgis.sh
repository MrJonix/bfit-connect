#!/bin/bash
# Legt beim ersten Start die PostGIS-Extension in der Anwendungs-DB und in template1 an
# (template1, damit auch die Test-DB von pytest-django PostGIS mitbringt).
set -e
for DB in template1 "$POSTGRES_DB"; do
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$DB" -c "CREATE EXTENSION IF NOT EXISTS postgis;"
done
