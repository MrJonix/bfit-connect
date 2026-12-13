"""Benachrichtigung des Betreibers nach der Prüfung der Inhaberschaft (im Prototyp: Konsole)."""
from django.core.mail import send_mail

from bestand.models import Pruefstatus

TEXTE = {
    Pruefstatus.BESTAETIGT: (
        "Ihre Inhaberschaft für „{restaurant}“ wurde bestätigt",
        "Guten Tag {name},\n\nwir haben Ihr Restaurant „{restaurant}“ telefonisch erreicht und Ihre Inhaberschaft "
        "bestätigt. Sie können ab sofort Ihre Restaurantangaben und Ihre Speisekarte pflegen:\n"
        "/betreiber/\n\nIhr BFIT-Connect-Team",
    ),
    Pruefstatus.ABGELEHNT: (
        "Ihre Inhaberschaft für „{restaurant}“ wurde abgelehnt",
        "Guten Tag {name},\n\nwir konnten Ihre Inhaberschaft für „{restaurant}“ beim Rückruf im Restaurant nicht "
        "bestätigen. Bei Fragen antworten Sie bitte auf diese E-Mail.\n\nIhr BFIT-Connect-Team",
    ),
}


def pruefergebnis_senden(inhaberschaft):
    """Sendet dem Betreiber das Ergebnis der Prüfung (bestätigt/abgelehnt)."""
    betreff, text = TEXTE[inhaberschaft.status]
    werte = {"restaurant": inhaberschaft.restaurant.name, "name": inhaberschaft.betreiber.name}
    return send_mail(betreff.format(**werte), text.format(**werte), None, [inhaberschaft.betreiber.user.email])
