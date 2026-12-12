# GraphHopper 11.1 (offizielles JAR aus dem GitHub-Release) auf Eclipse Temurin 21 JRE (arm64 + amd64)
FROM eclipse-temurin:21.0.13.1_2-jre

ARG GH_VERSION=11.1
# SHA-256 des Release-JARs (beim Erstellen des Grundgerüsts ermittelt)
ARG GH_SHA256=8462f758d9ea49edaded557cec5c687a0a24f004ec371cd4daaeb0534824ea33

RUN apt-get update \
 && apt-get install -y --no-install-recommends curl \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /graphhopper
RUN curl -fsSL -o graphhopper-web.jar \
      "https://github.com/graphhopper/graphhopper/releases/download/${GH_VERSION}/graphhopper-web-${GH_VERSION}.jar" \
 && echo "${GH_SHA256}  graphhopper-web.jar" | sha256sum -c -

COPY config.yml /graphhopper/config.yml

EXPOSE 8989
# Erster Start: importiert /data/region.osm.pbf nach /graphhopper/cache/graph (einige Minuten),
# danach wird der Graph aus dem Cache geladen.
CMD ["sh", "-c", "exec java $JAVA_OPTS -jar graphhopper-web.jar server config.yml"]
