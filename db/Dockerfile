# PostgreSQL 18 + PostGIS für arm64 und amd64.
# Das offizielle Image postgis/postgis:18-3.x wird nur für amd64 gebaut (siehe README „Abweichungen“).
# Gleiches Rezept wie dort: offizielles postgres-Image + PostGIS-Paket aus dem PGDG-Repository,
# das im postgres-Image bereits eingebunden ist.
FROM postgres:18.7-trixie

ARG POSTGIS_PAKET_VERSION=3.7.0+dfsg-3.pgdg13+1
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      "postgresql-18-postgis-3=${POSTGIS_PAKET_VERSION}" \
      "postgresql-18-postgis-3-scripts=${POSTGIS_PAKET_VERSION}" \
 && rm -rf /var/lib/apt/lists/*

COPY initdb-postgis.sh /docker-entrypoint-initdb.d/10_postgis.sh
