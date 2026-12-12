"""HTTP-Schnittstelle für P2: GET /api/weg → JSON (Logik in weg.logik)."""
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from bestand.models import Fortbewegungsart, Restaurant

from .logik import weganfrage_beantworten
from .routenberechnung import Koordinate


class Parameterfehler(ValueError):
    pass


def _fehler(text, status):
    return JsonResponse({"fehler": text}, status=status, json_dumps_params={"ensure_ascii": False})


def _zahl(get, name, minimum, maximum):
    wert = get.get(name, "").strip()
    if not wert:
        raise Parameterfehler(f"Parameter {name} fehlt.")
    try:
        zahl = float(wert)
    except ValueError:
        raise Parameterfehler(f"{name} muss eine Zahl sein, nicht „{wert}“.") from None
    if not minimum <= zahl <= maximum:
        raise Parameterfehler(f"{name} muss zwischen {minimum} und {maximum} liegen.")
    return zahl


@require_GET
def weg(request):
    get = request.GET
    try:
        start = Koordinate(lat=_zahl(get, "start_lat", -90, 90), lon=_zahl(get, "start_lon", -180, 180))
        art = get.get("art", "").strip() or Fortbewegungsart.ZU_FUSS
        if art not in Fortbewegungsart.values:
            raise Parameterfehler(f"art muss {' oder '.join(Fortbewegungsart.values)} sein, nicht „{art}“.")
        roh_id = get.get("restaurant_id", "").strip()
        if not roh_id:
            raise Parameterfehler("Parameter restaurant_id fehlt.")
        if not roh_id.isdigit():
            raise Parameterfehler(f"restaurant_id muss eine positive ganze Zahl sein, nicht „{roh_id}“.")
    except Parameterfehler as fehler:
        return _fehler(str(fehler), 400)

    restaurant = Restaurant.objects.filter(pk=int(roh_id)).first()
    if restaurant is None:
        return _fehler(f"Restaurant {roh_id} ist unbekannt.", 404)

    w = weganfrage_beantworten(start, restaurant, Fortbewegungsart(art))
    return JsonResponse({
        "quelle": w.quelle,
        "hinweis": w.hinweis,
        "entfernung_m": round(w.entfernung_m, 1),
        "dauer_min": round(w.dauer_min, 1),
        "wegpunkte": [[p.lat, p.lon] for p in w.wegpunkte],
        "fortbewegungsart": w.fortbewegungsart,
        "ziel": {"restaurant_id": restaurant.pk, "name": restaurant.name},
    }, json_dumps_params={"ensure_ascii": False})
