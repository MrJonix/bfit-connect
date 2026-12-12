"""HTTP-Schnittstelle für P1: GET /api/suche/ → JSON (Logik in suche.logik)."""
from datetime import datetime

from django.http import JsonResponse
from django.views.decorators.http import require_GET

from .logik import Filter, Suchanfrage, Suchfehler, suchanfrage_beantworten

WAHR = {"1", "true", "ja", "yes", "on"}
FALSCH = {"0", "false", "nein", "no", "off", ""}


def _liste(get, name):
    """Mehrfach- oder kommagetrennte Parameter: ?a=x&a=y oder ?a=x,y."""
    return [w.strip() for wert in get.getlist(name) for w in wert.split(",") if w.strip()]


def _zahl(get, name, pflicht=False, standard=None):
    wert = get.get(name)
    if wert is None or wert.strip() == "":
        if pflicht:
            raise Suchfehler(f"Parameter {name} fehlt.")
        return standard
    try:
        return float(wert)
    except ValueError:
        raise Suchfehler(f"{name} muss eine Zahl sein, nicht „{wert}“.") from None


def _bool(get, name):
    wert = get.get(name, "").strip().lower()
    if wert in WAHR:
        return True
    if wert in FALSCH:
        return False
    raise Suchfehler(f"{name} muss true oder false sein, nicht „{wert}“.")


def _zeitpunkt(get):
    wert = get.get("zeitpunkt")
    if not wert:
        return None
    try:
        return datetime.fromisoformat(wert.replace(" ", "+"))  # „+“ wird in URLs oft zu Leerzeichen
    except ValueError:
        raise Suchfehler(f"zeitpunkt muss im Format ISO 8601 sein, nicht „{wert}“.") from None


def anfrage_aus_parametern(get):
    """Baut aus den Query-Parametern eine Suchanfrage; wirft Suchfehler bei ungültigen Werten."""
    formen = _liste(get, "ernaehrungsform")
    if len(formen) > 1:
        raise Suchfehler("ernaehrungsform darf höchstens einmal angegeben werden.")
    filter_ = Filter(
        preisniveaus=_liste(get, "preisniveau"),
        ernaehrungsform=formen[0] if formen else None,
        ausgeschlossene_allergene=_liste(get, "ohne_allergene"),
        bevorzugte_kuechen=_liste(get, "kueche"),
        abgelehnte_kuechen=_liste(get, "ohne_kueche"),
        nur_geoeffnete=_bool(get, "nur_geoeffnete"),
    )
    return Suchanfrage(
        lat=_zahl(get, "lat", pflicht=True),
        lon=_zahl(get, "lon", pflicht=True),
        umkreis=_zahl(get, "umkreis", standard=1000),
        zeitpunkt=_zeitpunkt(get),
        filter=filter_,
    )


def treffer_als_dict(treffer):
    r = treffer.restaurant
    return {
        "id": r.pk,
        "name": r.name,
        "entfernung_m": round(treffer.entfernung, 1),
        "lage": {"lat": r.lage.y, "lon": r.lage.x},
        "preisniveau": r.preisniveau,
        "kuechen": r.kuechen,
        "anzahl_vegane_gerichte": r.anzahl_vegane_gerichte,
        "passende_gerichte": [
            {
                "id": g.pk,
                "name": g.name,
                "preis": str(g.preis),  # als Text, damit der Betrag exakt bleibt
                "ernaehrungsform": g.ernaehrungsform,
                "allergene": g.allergene,
                "allergenangabe_aktuell": g.allergenangabe_aktuell,
            }
            for g in treffer.passende_gerichte
        ],
    }


@require_GET
def suche(request):
    try:
        anfrage = anfrage_aus_parametern(request.GET)
    except Suchfehler as fehler:
        return JsonResponse({"fehler": str(fehler)}, status=400, json_dumps_params={"ensure_ascii": False})
    treffer = suchanfrage_beantworten(anfrage)
    return JsonResponse(
        {"anzahl": len(treffer), "treffer": [treffer_als_dict(t) for t in treffer]},
        json_dumps_params={"ensure_ascii": False},
    )
