"""Formulare des Betreiberdialogs."""
from decimal import Decimal

from django import forms
from django.contrib.auth import get_user_model, password_validation

from bestand.models import Allergen, Ernaehrungsform, Gericht, Kueche, Oeffnungszeit, Restaurant, Speisekarte


class RegistrierungForm(forms.Form):
    """Registrierung: legt Benutzer, Restaurantbetreiber und Inhaberschaft (beantragt) an."""

    name = forms.CharField(label="Ihr Name", max_length=200)
    kontakt = forms.CharField(label="Telefon / Kontakt", max_length=200)
    email = forms.EmailField(label="E-Mail (Benutzername)")
    passwort1 = forms.CharField(label="Passwort", widget=forms.PasswordInput, strip=False)
    passwort2 = forms.CharField(label="Passwort wiederholen", widget=forms.PasswordInput, strip=False)
    restaurant = forms.ModelChoiceField(
        label="Ihr Restaurant", queryset=Restaurant.objects.all(), widget=forms.RadioSelect,
        error_messages={"invalid_choice": "Bitte wählen Sie ein Restaurant aus dem Bestand.",
                        "required": "Bitte suchen und wählen Sie Ihr Restaurant."},
    )

    def __init__(self, *args, treffer=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Auswahl zeigt nur die Suchtreffer; gültig ist aber jedes Restaurant im Bestand
        self.fields["restaurant"].widget.choices = [
            (r.pk, f"{r.name} – {', '.join(t for t in (r.strasse + ' ' + r.hausnummer, r.ort) if t.strip())}")
            for r in (treffer or [])
        ]

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if get_user_model().objects.filter(username__iexact=email).exists():
            raise forms.ValidationError("Für diese E-Mail-Adresse gibt es bereits ein Konto.")
        return email

    def clean(self):
        daten = super().clean()
        p1, p2 = daten.get("passwort1"), daten.get("passwort2")
        if p1 and p2 and p1 != p2:
            self.add_error("passwort2", "Die Passwörter stimmen nicht überein.")
        elif p1:
            benutzer = get_user_model()(username=daten.get("email", ""), email=daten.get("email", ""),
                                        first_name=daten.get("name", ""))
            try:
                password_validation.validate_password(p1, benutzer)
            except forms.ValidationError as fehler:
                self.add_error("passwort1", fehler)
        return daten


class RestaurantForm(forms.ModelForm):
    """Restaurantangaben (Betreiberangaben)."""

    kuechen = forms.MultipleChoiceField(label="Küchen", choices=Kueche.choices, required=False,
                                        widget=forms.CheckboxSelectMultiple)
    angebot = forms.MultipleChoiceField(label="Angebot", choices=Ernaehrungsform.choices, required=False,
                                        widget=forms.CheckboxSelectMultiple)

    class Meta:
        model = Restaurant
        fields = ["name", "strasse", "hausnummer", "postleitzahl", "ort", "land", "kuechen", "preisniveau", "angebot"]
        labels = {"name": "Name", "strasse": "Straße", "hausnummer": "Hausnummer", "postleitzahl": "PLZ",
                  "ort": "Ort", "land": "Land", "preisniveau": "Preisniveau"}


class OeffnungszeitForm(forms.ModelForm):
    class Meta:
        model = Oeffnungszeit
        fields = ["tag", "von", "bis"]
        labels = {"tag": "Tag", "von": "von", "bis": "bis"}
        widgets = {"von": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
                   "bis": forms.TimeInput(attrs={"type": "time"}, format="%H:%M")}

    def clean(self):
        daten = super().clean()
        if daten.get("von") and daten.get("bis") and daten["von"] == daten["bis"]:
            raise forms.ValidationError("„von“ und „bis“ dürfen nicht gleich sein.")
        return daten


# Öffnungszeiten als Formset am Restaurant; „bis“ vor „von“ bedeutet: endet am Folgetag.
# Das Formset bearbeitet nur Öffnungszeiten dieses Restaurants (fremde IDs werden abgewiesen).
OeffnungszeitFormset = forms.inlineformset_factory(
    Restaurant, Oeffnungszeit, form=OeffnungszeitForm, extra=2, can_delete=True,
)


class SpeisekarteForm(forms.ModelForm):
    class Meta:
        model = Speisekarte
        fields = ["bezeichnung", "verweis"]
        labels = {"bezeichnung": "Bezeichnung", "verweis": "Verweis (z. B. Link zur Speisekarte)"}


class GerichtForm(forms.ModelForm):
    """Gericht mit 14 Allergen-Checkboxen und „keine Allergene“."""

    allergene = forms.MultipleChoiceField(label="Allergene (LMIV)", choices=Allergen.choices, required=False,
                                          widget=forms.CheckboxSelectMultiple)
    keine_allergene = forms.BooleanField(label="Keine der 14 Hauptallergene enthalten", required=False)

    class Meta:
        model = Gericht
        fields = ["name", "beschreibung", "preis", "ernaehrungsform", "allergene"]
        labels = {"name": "Name", "beschreibung": "Beschreibung", "preis": "Preis (€)",
                  "ernaehrungsform": "Ernährungsform"}
        widgets = {"beschreibung": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and self.instance.allergene_angegeben and not self.instance.allergene:
            self.initial["keine_allergene"] = True

    def clean_preis(self):
        preis = self.cleaned_data["preis"]
        if preis is not None and preis <= Decimal("0"):
            raise forms.ValidationError("Der Preis muss größer als 0 sein.")
        return preis

    def clean(self):
        daten = super().clean()
        allergene, keine = daten.get("allergene") or [], daten.get("keine_allergene")
        if allergene and keine:
            raise forms.ValidationError("Bitte entweder Allergene auswählen oder „keine Allergene“, nicht beides.")
        if not allergene and not keine:
            raise forms.ValidationError("Bitte Allergene auswählen oder „keine Allergene“ bestätigen.")
        return daten
