"""Betreiberdialog (SF-01 Registrierung, SF-03 Anmeldung, SF-05/06 Angebote erfassen)."""
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from bestand.models import Allergen, Inhaberschaft, Pruefstatus, Restaurant, Restaurantbetreiber, Speisekarte

from .forms import GerichtForm, RegistrierungForm, RestaurantForm, SpeisekarteForm
from .zugriff import eigenes_gericht_oder_404, eigenes_restaurant_oder_404

SUCHE_MAX = 20


# --------------------------------------------------------------------------- Registrierung (SF-01)

def _suchtreffer(suchbegriff):
    if not suchbegriff or len(suchbegriff.strip()) < 2:
        return []
    begriff = suchbegriff.strip()
    return list(Restaurant.objects.filter(Q(name__icontains=begriff) | Q(ort__icontains=begriff))
                .order_by("name", "pk")[:SUCHE_MAX])


def registrieren(request):
    suchbegriff = request.GET.get("suche", "") or request.POST.get("suche", "")
    treffer = _suchtreffer(suchbegriff)
    if request.method == "POST":
        # gewähltes Restaurant in der Auswahl behalten, auch wenn es nicht im aktuellen Suchergebnis ist
        gewaehlt = Restaurant.objects.filter(pk=request.POST.get("restaurant", "")).first() \
            if request.POST.get("restaurant", "").isdigit() else None
        if gewaehlt and gewaehlt not in treffer:
            treffer = [gewaehlt, *treffer]
        form = RegistrierungForm(request.POST, treffer=treffer)
        if form.is_valid():
            d = form.cleaned_data
            with transaction.atomic():
                benutzer = get_user_model().objects.create_user(
                    username=d["email"], email=d["email"], password=d["passwort1"], first_name=d["name"][:150])
                betreiber = Restaurantbetreiber.objects.create(user=benutzer, name=d["name"], kontakt=d["kontakt"])
                Inhaberschaft.objects.create(restaurant=d["restaurant"], betreiber=betreiber)
            return redirect("betreiber:registriert")
    else:
        form = RegistrierungForm(treffer=treffer)
    return render(request, "betreiber/registrieren.html",
                  {"form": form, "suche": suchbegriff, "treffer": treffer, "suche_max": SUCHE_MAX})


def registriert(request):
    return render(request, "betreiber/registriert.html")


# --------------------------------------------------------------------------- Betreiberbereich

def _betreiber_von(benutzer):
    return Restaurantbetreiber.objects.filter(user=benutzer).first()


@login_required
def uebersicht(request):
    betreiber = _betreiber_von(request.user)
    inhaberschaften = (Inhaberschaft.objects.filter(betreiber=betreiber).select_related("restaurant")
                       .order_by("-beantragt_am", "pk") if betreiber else [])
    return render(request, "betreiber/uebersicht.html",
                  {"betreiber": betreiber, "inhaberschaften": inhaberschaften, "BESTAETIGT": Pruefstatus.BESTAETIGT})


@login_required
def restaurant_bearbeiten(request, restaurant_id):
    restaurant = eigenes_restaurant_oder_404(request.user, restaurant_id)
    if request.method == "POST":
        form = RestaurantForm(request.POST, instance=restaurant)
        if form.is_valid():
            restaurant = form.save(commit=False)
            # Betreiberangaben vor externen Angaben: Stand der Betreiberangaben festhalten
            restaurant.betreiberangaben_stand = timezone.localdate()
            restaurant.save()
            messages.success(request, "Restaurantangaben gespeichert.")
            return redirect("betreiber:restaurant", restaurant_id=restaurant.pk)
    else:
        form = RestaurantForm(instance=restaurant)
    return render(request, "betreiber/restaurant.html", {"restaurant": restaurant, "form": form})


def _speisekarte(restaurant):
    """Erste Speisekarte des Restaurants (wird beim ersten Speichern angelegt)."""
    return restaurant.speisekarten.order_by("pk").first()


@login_required
def speisekarte(request, restaurant_id):
    restaurant = eigenes_restaurant_oder_404(request.user, restaurant_id)
    karte = _speisekarte(restaurant)
    gerichte = list(karte.gerichte.order_by("name", "pk")) if karte else []
    for g in gerichte:  # Anzeige mit deutschen Bezeichnungen statt Schlüsseln
        g.allergene_text = ", ".join(Allergen(a).label for a in g.allergene)
    karten_form = SpeisekarteForm(instance=karte or Speisekarte(restaurant=restaurant))
    neu_form = GerichtForm()
    if request.method == "POST":
        if "speisekarte_speichern" in request.POST:
            karten_form = SpeisekarteForm(request.POST, instance=karte or Speisekarte(restaurant=restaurant))
            if karten_form.is_valid():
                k = karten_form.save(commit=False)
                k.restaurant = restaurant  # nie aus dem Formular übernehmen
                k.save()
                messages.success(request, "Speisekarte gespeichert.")
                return redirect("betreiber:speisekarte", restaurant_id=restaurant.pk)
        else:
            neu_form = GerichtForm(request.POST)
            if neu_form.is_valid():
                if karte is None:
                    karte = Speisekarte.objects.create(restaurant=restaurant)
                _gericht_speichern(neu_form, karte)
                messages.success(request, f"Gericht „{neu_form.instance.name}“ angelegt.")
                return redirect("betreiber:speisekarte", restaurant_id=restaurant.pk)
    return render(request, "betreiber/speisekarte.html", {
        "restaurant": restaurant, "karte": karte, "gerichte": gerichte,
        "karten_form": karten_form, "form": neu_form,
    })


def _gericht_speichern(form, karte):
    gericht = form.save(commit=False)
    gericht.speisekarte = karte
    gericht.allergene = sorted(form.cleaned_data.get("allergene") or [])
    # Allergene durch den Betreiber gespeichert → angegeben und heute bestätigt
    gericht.allergene_angegeben = True
    gericht.bestaetigen()
    gericht.save()
    return gericht


@login_required
def gericht_bearbeiten(request, restaurant_id, gericht_id):
    restaurant = eigenes_restaurant_oder_404(request.user, restaurant_id)
    gericht = eigenes_gericht_oder_404(restaurant, gericht_id)
    if request.method == "POST":
        form = GerichtForm(request.POST, instance=gericht)
        if form.is_valid():
            _gericht_speichern(form, gericht.speisekarte)
            messages.success(request, f"Gericht „{gericht.name}“ gespeichert.")
            return redirect("betreiber:speisekarte", restaurant_id=restaurant.pk)
    else:
        form = GerichtForm(instance=gericht)
    return render(request, "betreiber/gericht.html", {"restaurant": restaurant, "gericht": gericht, "form": form})


@login_required
@require_POST
def gericht_loeschen(request, restaurant_id, gericht_id):
    restaurant = eigenes_restaurant_oder_404(request.user, restaurant_id)
    gericht = eigenes_gericht_oder_404(restaurant, gericht_id)
    karte = gericht.speisekarte
    # Regel {verweis oder mindestens ein Gericht}
    if not karte.verweis and karte.gerichte.count() <= 1:
        messages.error(request, "Das letzte Gericht kann nur gelöscht werden, wenn die Speisekarte einen Verweis hat.")
    else:
        name = gericht.name
        gericht.delete()
        messages.success(request, f"Gericht „{name}“ gelöscht.")
    return redirect("betreiber:speisekarte", restaurant_id=restaurant.pk)


@login_required
@require_POST
def gericht_bestaetigen(request, restaurant_id, gericht_id):
    """„Angaben bestätigen“: Allergenangaben sind weiterhin richtig (setzt zuletzt_bestaetigt_am)."""
    restaurant = eigenes_restaurant_oder_404(request.user, restaurant_id)
    gericht = eigenes_gericht_oder_404(restaurant, gericht_id)
    gericht.bestaetigen()
    gericht.save(update_fields=["zuletzt_bestaetigt_am"])
    messages.success(request, f"Angaben zu „{gericht.name}“ bestätigt.")
    return redirect("betreiber:speisekarte", restaurant_id=restaurant.pk)


@login_required
@require_POST
def alle_bestaetigen(request, restaurant_id):
    restaurant = eigenes_restaurant_oder_404(request.user, restaurant_id)
    karte = _speisekarte(restaurant)
    anzahl = 0
    if karte:
        for gericht in karte.gerichte.filter(allergene_angegeben=True):
            gericht.bestaetigen()
            gericht.save(update_fields=["zuletzt_bestaetigt_am"])
            anzahl += 1
    messages.success(request, f"Angaben für {anzahl} Gerichte bestätigt.")
    return redirect("betreiber:speisekarte", restaurant_id=restaurant.pk)
