# P4 Betreiber- und Verwaltungsdialog – Protokoll Browser-Durchlauf

- Datum: 13.12.2026, ca. 00:10–00:15 Uhr (MEZ)
- Git-Commit: `8fef756` (Branch `p4-dialoge`); Schritt 8 lief noch auf `370927b`, die Allergen-Anzeige wurde danach
  korrigiert (siehe Auffälligkeiten in `P4.md`)
- Browser: eingebauter Browser der Claude-Desktop-App (Chromium), Aufruf über `http://127.0.0.1:8000`
- Bestand: 6.100 echte OSM-Restaurants aus P3 (Regierungsbezirk Freiburg)
- Testkonten (nur lokal angelegt): Administrator `p4-verwaltung` (Superuser), Betreiber `wirt-p4@example.org`.
  Für den Test „fremdes Restaurant“ wurde per Django-Shell ein zweiter Betreiber mit bestätigter Inhaberschaft für
  „Schloss Seeheim“ (ID 16075) angelegt, für Schritt 6 ein weiterer Antrag auf dasselbe Restaurant.

| Nr. | Schritt | Beobachtetes Ergebnis | ok |
|---:|---|---|:---:|
| 1 | `/betreiber/registrieren/?suche=Adler`: Suche nach Name | 20 Treffer (Hinweis „höchstens 20 Treffer“), darunter „Adler – Mainaustraße 161, Konstanz“ | ✔ |
| 2 | Formular ausgefüllt (Name, Telefon, E-Mail, Passwort 2×), „Adler Konstanz“ (ID 15897) gewählt, „Registrieren“ | `POST … 302` → `/betreiber/registriert/` mit „**Wir rufen Ihr Restaurant zur Prüfung an.**“ In der DB: Inhaberschaft Adler ↔ „Anna Adler (Test)“, Status `beantragt`, beantragt_am 13.12.2026 | ✔ |
| 3 | Anmeldung als Betreiber, `/betreiber/` | Liste zeigt „Adler – beantragt – 13.12.2026 – Wir rufen Ihr Restaurant zur Prüfung an.“, keine Bearbeiten-Links | ✔ |
| 4 | URL `/betreiber/restaurant/15897/` direkt aufgerufen (noch nicht bestätigt) | **HTTP 404** | ✔ |
| 5 | Abmelden; Admin-Anmeldung `/admin/`, Inhaberschaften, Filter „beantragt“ | Liste mit Spalten Restaurant, Ort, Betreiber, Kontakt laut Betreiber, Status, beantragt am; Filter nach Status rechts (`p4_admin_beantragt.jpg`) | ✔ |
| 6 | Aktion „Inhaberschaft bestätigen (nach Rückruf)“ für Adler | Meldung „1 Inhaberschaft(en) bestätigt; Betreiber per E-Mail benachrichtigt.“ (`p4_admin_bestaetigt.jpg`). In `docker compose logs app` erscheint die Mail (siehe unten) | ✔ |
| 7 | Zweiter Antrag auf das bereits bestätigte „Schloss Seeheim“ → Aktion „bestätigen“ | rote Meldung „„Schloss Seeheim“ hat bereits eine bestätigte Inhaberschaft. Der Antrag von Zweiter Antragsteller bleibt beantragt.“, keine Ausnahme, keine Mail (`p4_admin_zweite_bestaetigung.jpg`) | ✔ |
| 8 | Admin ab-, Betreiber angemeldet; Speisekarte Adler: Gericht „Käsespätzle“, Preis **0**, vegetarisch, Allergene Gluten/Eier/Milch | Formularfehler „Der Preis muss größer als 0 sein.“, nichts gespeichert (`p4_preis_0.jpg`) | ✔ |
| 9 | Preis auf 12,80 geändert, „Gericht anlegen“ | „Gericht „Käsespätzle“ angelegt.“ In der DB: preis 12.80, allergene `[eier, glutenhaltiges_getreide, milch]`, allergene_angegeben `True`, zuletzt_bestaetigt_am 2026-12-13 (`p4_gericht_angelegt.jpg`, noch mit Schlüsseln statt Bezeichnungen, danach korrigiert) | ✔ |
| 10 | Restaurantangaben: PLZ 78464, Küche „deutsch“, Speichern | „Restaurantangaben gespeichert.“, „Betreiberangaben vom 13.12.2026“. DB: kuechen `['deutsch']`, betreiberangaben_stand 2026-12-13 | ✔ |
| 11 | Fremde ID in der URL: `/betreiber/restaurant/16075/` und `/betreiber/restaurant/16075/speisekarte/` | jeweils **HTTP 404**; Schloss Seeheim unverändert (0 Gerichte, betreiberangaben_stand leer) | ✔ |
| 12 | Nicht existierende ID `/betreiber/restaurant/999999/` | HTTP 404 (gleiche Antwort wie bei fremder ID) | ✔ |
| 13 | Abmelden; 6 × Anmeldung mit falschem Passwort | Versuch 1–5: „E-Mail oder Passwort ist falsch. Nach 6 Fehlversuchen …“ (HTTP 200); axes zählt `failures_since_start = 5`. Versuch 6: **HTTP 429**, Sperrseite „Anmeldung vorübergehend gesperrt … für 0:30:00 … auch mit dem richtigen Passwort“ | ✔ |
| 14 | 7. Versuch mit **richtigem** Passwort | **HTTP 429**, Sperrseite (`p4_gesperrt.jpg`), keine Anmeldung | ✔ |
| 15 | `docker compose exec app python manage.py axes_reset_username wirt-p4@example.org`, erneut anmelden | „1 attempts removed.“; Anmeldung erfolgreich, `/betreiber/` zeigt „Adler – bestätigt – Angaben · Speisekarte“ | ✔ |

Auszug aus dem Server-Log zu Schritt 13/14:

```
"POST /betreiber/anmelden/ HTTP/1.1" 200 2746    (5. Fehlversuch)
"POST /betreiber/anmelden/ HTTP/1.1" 429 2256    (6. Fehlversuch → Sperre)
"POST /betreiber/anmelden/ HTTP/1.1" 429 2256    (7. Versuch, richtiges Passwort)
```

Benachrichtigung aus Schritt 6 (Konsole, `docker compose logs app`):

```
Subject: Ihre Inhaberschaft für „Adler“ wurde bestätigt   (im Log MIME-kodiert)
From: BFIT-Connect <noreply@bfit-connect.example>
To: wirt-p4@example.org

Guten Tag Anna Adler (Test),

wir haben Ihr Restaurant „Adler“ telefonisch erreicht und Ihre Inhaberschaft bestätigt. Sie können ab sofort
Ihre Restaurantangaben und Ihre Speisekarte pflegen:
/betreiber/

Ihr BFIT-Connect-Team
```

Nicht im Browser durchgespielt, aber per Test abgedeckt: Ablehnen mit Mail, Gericht bearbeiten/löschen und
„Angaben bestätigen“, POST-Angriffe auf fremde IDs, CSRF, Sperre des Admin-Logins, Ablauf der Sperrzeit.
