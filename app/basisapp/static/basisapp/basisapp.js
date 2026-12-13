// Simulation der Basis-App: Suche (P1) und Weg (P2) aufrufen, Ergebnis auf der Karte zeigen und prüfen.
// Alle Texte aus den Antworten werden mit textContent gesetzt (Namen stammen aus OSM bzw. von Betreibern).
"use strict";

const $ = (id) => document.getElementById(id);
const form = $("suchform");

// ------------------------------------------------------------------ Karte
const karte = L.map("karte").setView([47.6586, 9.1772], 14);
// Standard: Kacheln von OpenStreetMap Deutschland (FOSSGIS). Die Kachelserver von openstreetmap.org (und CARTO)
// verlangen einen Referer; Browser wie Waterfox senden ihn an fremde Seiten nicht und bekommen dann
// „Access blocked“- bzw. „API key required“-Kacheln. openstreetmap.org bleibt als Ebene wählbar.
const kartenstile = {
  "OSM Deutschland (Standard)": L.tileLayer("https://tile.openstreetmap.de/{z}/{x}/{y}.png", {
    maxZoom: 18, attribution: "© OpenStreetMap-Mitwirkende, Kacheln: openstreetmap.de",
  }),
  "OpenStreetMap.org": L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19, referrerPolicy: "strict-origin-when-cross-origin",
    attribution: "© OpenStreetMap-Mitwirkende",
  }),
};
kartenstile["OSM Deutschland (Standard)"].addTo(karte);
L.control.layers(kartenstile, null, { position: "topright" }).addTo(karte);

const startMarker = L.marker([47.6586, 9.1772], { draggable: true, title: "Standort" }).addTo(karte);
const umkreisKreis = L.circle([47.6586, 9.1772], { radius: 1000, color: "#0b5cad", weight: 1, fillOpacity: 0.05 }).addTo(karte);
const trefferEbene = L.layerGroup().addTo(karte);
const wegEbene = L.layerGroup().addTo(karte);
let letzteTreffer = [];

function standortSetzen(lat, lon, verschieben = false) {
  $("lat").value = lat.toFixed(6);
  $("lon").value = lon.toFixed(6);
  startMarker.setLatLng([lat, lon]);
  umkreisKreis.setLatLng([lat, lon]);
  if (verschieben) karte.setView([lat, lon]);
}

karte.on("click", (e) => standortSetzen(e.latlng.lat, e.latlng.lng));
startMarker.on("dragend", () => { const p = startMarker.getLatLng(); standortSetzen(p.lat, p.lng); });
document.querySelectorAll("button[data-ort]").forEach((b) => b.addEventListener("click", () => {
  const [lat, lon] = b.dataset.ort.split(",").map(Number);
  standortSetzen(lat, lon, true);
}));
$("umkreis").addEventListener("input", () => {
  $("umkreis_text").textContent = `${$("umkreis").value} m`;
  umkreisKreis.setRadius(Number($("umkreis").value));
});
["lat", "lon"].forEach((id) => $(id).addEventListener("change", () =>
  standortSetzen(Number($("lat").value), Number($("lon").value), true)));

// ------------------------------------------------------------------ Hilfen
function luftlinie(lat1, lon1, lat2, lon2) {
  // Haversine in Metern (Kugel, r = 6371 km) – Vergleichswert zur PostGIS-Entfernung
  const r = 6371008.8, rad = Math.PI / 180;
  const dlat = (lat2 - lat1) * rad, dlon = (lon2 - lon1) * rad;
  const a = Math.sin(dlat / 2) ** 2 + Math.cos(lat1 * rad) * Math.cos(lat2 * rad) * Math.sin(dlon / 2) ** 2;
  return 2 * r * Math.asin(Math.sqrt(a));
}

function el(tag, text, klasse) {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = text;
  if (klasse) e.className = klasse;
  return e;
}

const pruefliste = [];
function pruefungenStart() { pruefliste.length = 0; $("pruefungen").replaceChildren(); }
function pruefe(bedingung, text) {
  pruefliste.push(bedingung);
  $("pruefungen").append(el("li", `${bedingung ? "✔" : "✘"} ${text}`, bedingung ? "ok" : "fehler"));
}
function info(text) { $("pruefungen").append(el("li", `ℹ ${text}`, "hinweis")); }

async function abrufen(pfad, parameter) {
  const url = `${pfad}?${parameter.toString()}`;
  $("anfrage_url").textContent = `GET ${url}`;
  $("anfrage_url").href = url;
  const t0 = performance.now();
  const antwort = await fetch(url, { headers: { Accept: "application/json" } });
  const dauer = performance.now() - t0;
  const text = await antwort.text();
  let daten = null;
  try { daten = JSON.parse(text); } catch { /* keine JSON-Antwort */ }
  $("anfrage_status").textContent =
    `HTTP ${antwort.status} · ${dauer.toFixed(0)} ms (im Browser gemessen) · ${(text.length / 1024).toFixed(1)} KB`;
  $("antwort_json").textContent = daten ? JSON.stringify(daten, null, 2) : text.slice(0, 5000);
  return { antwort, daten, dauer };
}

function parameterAusFormular() {
  const p = new URLSearchParams();
  for (const [name, wert] of new FormData(form)) {
    if (wert !== "") p.append(name, wert);
  }
  return p;
}

// ------------------------------------------------------------------ Suche (P1)
form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const p = parameterAusFormular();
  const lat = Number(p.get("lat")), lon = Number(p.get("lon")), umkreis = Number(p.get("umkreis"));
  trefferEbene.clearLayers(); wegEbene.clearLayers();
  $("treffer").replaceChildren();
  $("treffer_titel").textContent = "Treffer";
  letzteTreffer = [];
  pruefungenStart();

  let ergebnis;
  try { ergebnis = await abrufen("/api/suche", p); } catch (fehler) {
    pruefe(false, `Suche nicht erreichbar: ${fehler}`); return;
  }
  const { antwort, daten } = ergebnis;
  pruefe(antwort.ok, `Suche antwortet mit HTTP ${antwort.status}`);
  if (!antwort.ok || !daten) { if (daten && daten.fehler) info(`Fehlermeldung: ${daten.fehler}`); return; }

  const treffer = daten.treffer;
  letzteTreffer = treffer;
  $("treffer_titel").textContent = `Treffer (${daten.anzahl})`;
  pruefe(daten.anzahl === treffer.length, `anzahl (${daten.anzahl}) = Länge der Trefferliste`);

  // Prüfungen gegen die Regeln der Suche
  const abweichungen = treffer.map((t) => Math.abs(luftlinie(lat, lon, t.lage.lat, t.lage.lon) - t.entfernung_m));
  pruefe(treffer.every((t) => t.entfernung_m <= umkreis + 0.5), `alle Treffer innerhalb ${umkreis} m`);
  pruefe(treffer.every((t, i) => i === 0 || treffer[i - 1].entfernung_m <= t.entfernung_m), "nach Entfernung aufsteigend sortiert");
  pruefe(treffer.every((t, i) => abweichungen[i] <= Math.max(5, t.entfernung_m * 0.005)),
    `Entfernung passt zur selbst berechneten Luftlinie (max. Abweichung ${Math.max(0, ...abweichungen).toFixed(1)} m)`);

  const alleGerichte = treffer.flatMap((t) => t.passende_gerichte);
  const ohne = p.getAll("ohne_allergene");
  if (ohne.length) {
    pruefe(alleGerichte.every((g) => g.allergene_angegeben && !g.allergene.some((a) => ohne.includes(a))),
      `kein ausgeliefertes Gericht enthält ${ohne.join(", ")}, alle mit Allergenangabe`);
  }
  const form_ = p.get("ernaehrungsform");
  if (form_ === "vegan") pruefe(alleGerichte.every((g) => g.ernaehrungsform === "vegan"), "alle Gerichte vegan");
  if (form_ === "vegetarisch") {
    pruefe(alleGerichte.every((g) => ["vegan", "vegetarisch"].includes(g.ernaehrungsform)), "alle Gerichte vegetarisch oder vegan");
  }
  if ((ohne.length || (form_ && form_ !== "omnivor"))) {
    pruefe(treffer.every((t) => t.passende_gerichte.length > 0), "jeder Treffer hat mindestens ein passendes Gericht");
  }
  const kuechen = p.getAll("kueche"), ohneKueche = p.getAll("ohne_kueche"), preise = p.getAll("preisniveau");
  if (kuechen.length) pruefe(treffer.every((t) => t.kuechen.some((k) => kuechen.includes(k))), `jeder Treffer hat eine Küche aus ${kuechen.join(", ")}`);
  if (ohneKueche.length) pruefe(treffer.every((t) => !t.kuechen.some((k) => ohneKueche.includes(k))), `kein Treffer mit Küche ${ohneKueche.join(", ")}`);
  if (preise.length) pruefe(treffer.every((t) => t.preisniveau === null || preise.includes(t.preisniveau)), `Preisniveau in ${preise.join(", ")} oder ohne Angabe`);
  if (!treffer.length) info("Keine Treffer – Umkreis vergrößern oder Filter lockern. (Gerichte gibt es nur, wo Betreiber sie gepflegt haben.)");

  // Anzeige
  treffer.forEach((t, i) => {
    const marker = L.marker([t.lage.lat, t.lage.lon], {
      icon: L.divIcon({ className: "", html: `<div class="nummer">${i + 1}</div>`, iconSize: [22, 22] }),
      title: t.name,
    }).addTo(trefferEbene);
    marker.on("click", () => wegAnfragen(t, i));

    const li = el("li");
    li.id = `treffer_${i}`;
    const kopf = el("div");
    kopf.append(el("strong", t.name), ` · ${Math.round(t.entfernung_m)} m`);
    li.append(kopf);
    const details = [t.kuechen.join(", ") || "Küche unbekannt", t.preisniveau || "Preis unbekannt",
      `${t.anzahl_vegane_gerichte} vegane Gerichte`];
    li.append(el("div", details.join(" · "), "hinweis"));
    if (t.passende_gerichte.length) {
      const ul = el("ul", undefined, "gerichte");
      t.passende_gerichte.forEach((g) => {
        const zeile = el("li", `${g.name} – ${g.preis} € – ${g.ernaehrungsform} – `);
        zeile.append(g.allergene_angegeben
          ? el("span", g.allergene.length ? g.allergene.join(", ") : "keine Allergene")
          : el("span", "keine Allergenangabe", "ohne_angabe"));
        ul.append(zeile);
      });
      li.append(ul);
    }
    li.addEventListener("click", () => wegAnfragen(t, i));
    $("treffer").append(li);
  });
  if (treffer.length) {
    karte.fitBounds(L.latLngBounds([[lat, lon], ...treffer.map((t) => [t.lage.lat, t.lage.lon])]).pad(0.1));
  } else {
    karte.fitBounds(umkreisKreis.getBounds());
  }
});

// ------------------------------------------------------------------ Weg (P2)
async function wegAnfragen(t, i) {
  document.querySelectorAll("#treffer li.aktiv, .nummer.aktiv").forEach((x) => x.classList.remove("aktiv"));
  $(`treffer_${i}`).classList.add("aktiv");
  wegEbene.clearLayers();
  pruefungenStart();

  const start = { lat: Number($("lat").value), lon: Number($("lon").value) };
  const art = $("art").value;
  const p = new URLSearchParams({ start_lat: start.lat, start_lon: start.lon, restaurant_id: t.id, art });
  let ergebnis;
  try { ergebnis = await abrufen("/api/weg", p); } catch (fehler) {
    pruefe(false, `Weg nicht erreichbar: ${fehler}`); return;
  }
  const { antwort, daten } = ergebnis;
  pruefe(antwort.ok, `Weg antwortet mit HTTP ${antwort.status}`);
  if (!antwort.ok || !daten) { if (daten && daten.fehler) info(`Fehlermeldung: ${daten.fehler}`); return; }

  const punkte = daten.wegpunkte;
  const istGraphhopper = daten.quelle === "graphhopper";
  pruefe(istGraphhopper, `Quelle: ${daten.quelle}${daten.hinweis ? ` (${daten.hinweis})` : ""}`);
  pruefe(daten.ziel.restaurant_id === t.id, `Ziel ist das gewählte Restaurant (${daten.ziel.name})`);
  pruefe(punkte.length >= 2, `${punkte.length} Wegpunkte`);

  const grenze = art === "zu_fuss" ? 200 : 300;
  const anfang = luftlinie(start.lat, start.lon, punkte[0][0], punkte[0][1]);
  const ende = luftlinie(t.lage.lat, t.lage.lon, punkte.at(-1)[0], punkte.at(-1)[1]);
  pruefe(anfang <= grenze, `Weg beginnt ${anfang.toFixed(0)} m vom Standort (≤ ${grenze} m)`);
  pruefe(ende <= grenze, `Weg endet ${ende.toFixed(0)} m vom Restaurant (≤ ${grenze} m)`);

  let laenge = 0;
  for (let k = 1; k < punkte.length; k++) laenge += luftlinie(...punkte[k - 1], ...punkte[k]);
  const direkt = luftlinie(start.lat, start.lon, t.lage.lat, t.lage.lon);
  pruefe(daten.entfernung_m + 1 >= direkt * 0.99 - grenze,
    `Weglänge ${(daten.entfernung_m / 1000).toFixed(2)} km ≥ Luftlinie ${(direkt / 1000).toFixed(2)} km (abzüglich Einrasten)`);
  if (istGraphhopper) {
    pruefe(Math.abs(laenge - daten.entfernung_m) <= Math.max(20, daten.entfernung_m * 0.05),
      `Länge der Wegpunkte ${(laenge / 1000).toFixed(2)} km passt zu entfernung_m`);
  }
  const kmh = daten.dauer_min > 0 ? (daten.entfernung_m / 1000) / (daten.dauer_min / 60) : 0;
  pruefe(art === "zu_fuss" ? kmh > 2 && kmh < 7 : kmh > 5 && kmh < 130,
    `Dauer ${daten.dauer_min.toFixed(1)} min → ${kmh.toFixed(1)} km/h plausibel für ${art === "zu_fuss" ? "zu Fuß" : "Fahrzeug"}`);

  // Anzeige: GraphHopper durchgezogen blau, Luftlinie gestrichelt rot
  const linie = L.polyline(punkte, istGraphhopper
    ? { color: "#0b5cad", weight: 5, opacity: 0.8 }
    : { color: "#c0392b", weight: 4, dashArray: "8 8" }).addTo(wegEbene);
  linie.bindTooltip(`${daten.ziel.name}: ${(daten.entfernung_m / 1000).toFixed(2)} km, ${daten.dauer_min.toFixed(0)} min (${daten.quelle})`,
    { sticky: true });
  linie.openTooltip();
  karte.fitBounds(linie.getBounds().pad(0.15));
}
