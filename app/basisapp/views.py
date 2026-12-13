"""Simulation der Basis-App: eine Seite, die /api/suche und /api/weg aufruft und die Antworten anzeigt."""
from django.shortcuts import render

from bestand.models import Allergen, Ernaehrungsform, Fortbewegungsart, Kueche, Preisniveau


def startseite(request):
    # Auswahlwerte direkt aus den Models, damit die Oberfläche zu den Schnittstellen passt
    return render(request, "basisapp/start.html", {
        "kuechen": Kueche.choices,
        "allergene": Allergen.choices,
        "preisniveaus": Preisniveau.choices,
        "ernaehrungsformen": Ernaehrungsform.choices,
        "arten": Fortbewegungsart.choices,
    })
