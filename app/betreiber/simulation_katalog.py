"""Ausgedachte, aber realistische Speisekarten je Restaurantart für die Betreiber-Simulation.

Allergen-Kürzel (LMIV): G glutenhaltiges Getreide, K Krebstiere, E Eier, F Fisch, N Erdnüsse, S Soja, M Milch,
SF Schalenfrüchte, SL Sellerie, SE Senf, SS Sesam, SU Schwefeldioxid/Sulfite, L Lupinen, W Weichtiere.
Ernährungsform: v = vegan, vg = vegetarisch, o = omnivor. Preis = Grundpreis bei Preisniveau „mittel“.
"""
import re

ALLERGEN_KUERZEL = {
    "G": "glutenhaltiges_getreide", "K": "krebstiere", "E": "eier", "F": "fisch", "N": "erdnuesse",
    "S": "sojabohnen", "M": "milch", "SF": "schalenfruechte", "SL": "sellerie", "SE": "senf",
    "SS": "sesamsamen", "SU": "schwefeldioxid_und_sulfite", "L": "lupinen", "W": "weichtiere",
}
FORMEN = {"v": "vegan", "vg": "vegetarisch", "o": "omnivor"}

# Art: (Name, Beschreibung, Form, Allergene, Grundpreis)
GERICHTE = {
    "cafe": [
        ("Espresso", "", "v", "", 2.40),
        ("Cappuccino", "mit Vollmilch", "vg", "M", 3.60),
        ("Hafer-Cappuccino", "mit Haferdrink", "v", "G", 4.10),
        ("Latte Macchiato", "", "vg", "M", 3.90),
        ("Flat White", "doppelter Espresso, Milchschaum", "vg", "M", 3.90),
        ("Filterkaffee", "frisch gebrüht", "v", "", 2.90),
        ("Chai Latte", "", "vg", "M", 4.20),
        ("Heiße Schokolade mit Sahne", "", "vg", "M", 3.80),
        ("Schwarzwälder Kirschtorte", "", "vg", "G,E,M", 4.60),
        ("Käsekuchen", "nach Hausrezept", "vg", "G,E,M", 3.90),
        ("Apfelstrudel mit Vanillesoße", "", "vg", "G,E,M,SF", 4.80),
        ("Rüblitorte", "mit Haselnüssen", "vg", "G,E,M,SF", 4.20),
        ("Zwetschgenkuchen", "saisonal", "vg", "G,E,M", 3.80),
        ("Linzer Torte", "", "vg", "G,E,M,SF", 4.20),
        ("Veganer Schokokuchen", "", "v", "G,S", 4.20),
        ("Bananenbrot", "vegan, mit Walnüssen", "v", "G,SF", 3.50),
        ("Butter-Croissant", "", "vg", "G,E,M", 2.60),
        ("Zimtschnecke", "", "vg", "G,E,M", 3.20),
    ],
    "eiscafe": [
        ("Espresso", "", "v", "", 2.30),
        ("Cappuccino", "", "vg", "M", 3.50),
        ("Eiskaffee", "mit Vanilleeis und Sahne", "vg", "M", 5.50),
        ("Spaghettieis", "", "vg", "M", 6.90),
        ("Erdbeerbecher", "mit frischen Erdbeeren", "vg", "M", 7.50),
        ("Bananensplit", "mit Schokoladensoße und Mandeln", "vg", "M,SF", 7.20),
        ("Amarenabecher", "", "vg", "M", 6.90),
        ("Sorbet-Becher", "Zitrone, Mango, Himbeere", "v", "", 5.90),
        ("Nussbecher", "Haselnuss, Walnuss, Krokant", "vg", "M,SF", 7.20),
        ("Waffel mit heißen Kirschen", "", "vg", "G,E,M", 5.90),
    ],
    "asia": [
        ("Frühlingsrollen (4 Stück)", "mit süß-saurer Soße", "v", "G,S,SS", 5.50),
        ("Sommerrollen mit Tofu", "mit Erdnusssoße", "v", "S,N", 6.50),
        ("Gebratene Nudeln mit Gemüse", "", "v", "G,S,SS", 10.90),
        ("Gebratene Nudeln mit Hähnchen", "", "o", "G,E,S,SS", 12.50),
        ("Gebratener Reis mit Ei", "", "vg", "E,S", 10.50),
        ("Rotes Curry mit Tofu", "Kokosmilch, Bambus, Thai-Basilikum", "v", "S", 12.90),
        ("Grünes Curry mit Hähnchen", "Kokosmilch, Auberginen", "o", "F,K", 13.90),
        ("Pad Thai mit Garnelen", "Reisnudeln, Erdnüsse, Limette", "o", "K,E,N,F,S", 14.50),
        ("Pho Bo", "Reisnudelsuppe mit Rindfleisch", "o", "F,SL", 13.50),
        ("Bun Chay", "Reisnudelsalat mit Tofu und Erdnüssen", "v", "S,N", 11.90),
        ("Knusprige Ente mit Gemüse", "", "o", "G,S,SS,SL", 16.90),
        ("Hähnchen süß-sauer", "mit Reis", "o", "G,E,S", 12.90),
        ("Tom Kha Gai", "Kokossuppe mit Hähnchen", "o", "F,K", 6.50),
        ("Mango Sticky Rice", "", "v", "SS", 5.90),
    ],
    "sushi": [
        ("Miso-Suppe", "mit Tofu und Wakame", "o", "S,F", 3.90),
        ("Edamame", "mit Meersalz", "v", "S", 4.50),
        ("Gyoza mit Gemüse (6 Stück)", "", "v", "G,S,SS", 6.50),
        ("Kappa Maki (6 Stück)", "Gurke", "v", "SS", 4.50),
        ("Avocado Maki (6 Stück)", "", "v", "SS", 4.90),
        ("Sake Maki (6 Stück)", "Lachs", "o", "F,SS", 5.90),
        ("Sake Nigiri (2 Stück)", "Lachs", "o", "F", 5.50),
        ("California Roll (8 Stück)", "Surimi, Avocado, Mayonnaise", "o", "K,E,F,SS", 9.90),
        ("Ebi Tempura Roll (8 Stück)", "", "o", "K,G,E,SS", 11.90),
        ("Sushi-Mittagsmenü (14 Stück)", "", "o", "F,K,SS,S,E", 16.90),
        ("Yaki Udon mit Gemüse", "", "v", "G,S,SS", 12.50),
        ("Chicken Teriyaki", "mit Reis", "o", "G,S,SS", 13.90),
        ("Tonkotsu Ramen", "Schweinebrühe, Ei, Chashu", "o", "G,E,S,SS", 14.90),
        ("Mochi-Eis (3 Stück)", "", "vg", "M", 5.50),
    ],
    "indisch": [
        ("Gemüse-Samosa (2 Stück)", "", "v", "G", 5.50),
        ("Pakora", "Gemüse im Kichererbsenteig", "v", "", 5.90),
        ("Chicken Tikka Masala", "mit Basmatireis", "o", "M,SF", 15.90),
        ("Butter Chicken", "mit Basmatireis", "o", "M,SF", 15.90),
        ("Lamm Rogan Josh", "", "o", "M", 17.50),
        ("Palak Paneer", "Spinat mit Käse", "vg", "M", 13.90),
        ("Dal Tadka", "gelbe Linsen", "v", "", 11.90),
        ("Chana Masala", "Kichererbsen-Curry", "v", "SE", 11.90),
        ("Gemüse-Biryani", "", "vg", "M,SF", 13.50),
        ("Garlic Naan", "", "vg", "G,M", 3.50),
        ("Mango Lassi", "", "vg", "M", 4.20),
    ],
    "italienisch": [
        ("Bruschetta", "Tomaten, Knoblauch, Basilikum", "v", "G", 6.50),
        ("Insalata Caprese", "", "vg", "M", 9.50),
        ("Pizza Margherita", "", "vg", "G,M", 9.50),
        ("Pizza Marinara", "ohne Käse", "v", "G", 8.50),
        ("Pizza Funghi", "", "vg", "G,M", 11.00),
        ("Pizza Salami", "", "o", "G,M", 11.50),
        ("Pizza Tonno", "Thunfisch, Zwiebeln", "o", "G,M,F", 12.00),
        ("Pizza Diavola", "scharfe Salami", "o", "G,M", 12.50),
        ("Spaghetti Aglio e Olio", "", "v", "G", 10.50),
        ("Penne all'Arrabbiata", "", "v", "G,SL", 10.90),
        ("Spaghetti Carbonara", "", "o", "G,E,M", 13.50),
        ("Lasagne al Forno", "", "o", "G,E,M,SL", 13.90),
        ("Gnocchi al Pesto", "", "vg", "G,E,M,SF", 13.50),
        ("Risotto ai Funghi", "", "vg", "M,SL,SU", 14.50),
        ("Saltimbocca alla Romana", "mit Rosmarinkartoffeln", "o", "M,SU", 21.50),
        ("Tiramisu", "", "vg", "G,E,M", 6.50),
        ("Panna Cotta", "", "vg", "M", 5.90),
    ],
    "deutsch": [
        ("Kartoffelsuppe", "", "v", "SL", 6.50),
        ("Maultaschen in der Brühe", "", "o", "G,E,SL", 8.90),
        ("Geschmälzte Maultaschen", "mit Kartoffelsalat", "o", "G,E,SL,SE", 13.90),
        ("Käsespätzle mit Röstzwiebeln", "", "vg", "G,E,M", 13.50),
        ("Linsen mit Spätzle und Saitenwürstle", "", "o", "G,E,SL,SE", 14.50),
        ("Schweineschnitzel mit Pommes", "", "o", "G,E", 16.90),
        ("Wiener Schnitzel vom Kalb", "mit Kartoffelsalat", "o", "G,E,M,SE", 26.50),
        ("Zwiebelrostbraten mit Spätzle", "", "o", "G,E,M,SL,SU", 24.90),
        ("Felchenfilet vom Bodensee", "mit Salzkartoffeln", "o", "F,M", 22.90),
        ("Kretzerfilet in Mandelbutter", "Bodensee-Barsch", "o", "F,M,SF", 26.90),
        ("Flammkuchen Elsässer Art", "Speck, Zwiebeln", "o", "G,M", 11.50),
        ("Gemüse-Flammkuchen", "vegan", "v", "G", 11.50),
        ("Großer Salatteller", "mit Hausdressing", "v", "SE,SU", 11.90),
        ("Apfelküchle mit Vanilleeis", "", "vg", "G,E,M", 7.50),
        ("Rote Grütze mit Vanillesoße", "", "vg", "M", 6.50),
    ],
    "imbiss": [
        ("Currywurst mit Pommes", "", "o", "SE,SL", 7.90),
        ("Vegane Currywurst mit Pommes", "", "v", "S,SE,SL", 7.90),
        ("Bratwurst im Brötchen", "", "o", "G,SE", 4.50),
        ("Leberkäsweckle", "", "o", "G,SE", 4.20),
        ("Schnitzelbrötchen", "", "o", "G,E,SE", 6.50),
        ("Pommes rot-weiß", "", "vg", "E,SE", 4.00),
        ("Chicken Nuggets (9 Stück)", "", "o", "G,SL", 6.90),
        ("Gemischter Salat", "", "v", "SE", 5.90),
    ],
    "tuerkisch": [
        ("Döner im Brot", "mit Salat und Joghurtsoße", "o", "G,M,SS", 7.50),
        ("Dürüm Döner", "", "o", "G,M", 8.50),
        ("Dönerteller mit Pommes", "", "o", "M", 12.50),
        ("Lahmacun mit Salat", "", "o", "G,M", 7.00),
        ("Falafel im Brot", "mit Hummus", "v", "G,SS", 7.00),
        ("Falafelteller", "mit Salat und Hummus", "v", "SS", 10.50),
        ("Halloumi im Brot", "", "vg", "G,M,SS", 7.50),
        ("Pide mit Spinat und Schafskäse", "", "vg", "G,E,M", 9.50),
        ("Linsensuppe", "", "v", "SL", 5.00),
        ("Pommes", "", "v", "", 3.50),
        ("Baklava (3 Stück)", "", "vg", "G,M,SF", 4.50),
        ("Ayran", "", "vg", "M", 2.50),
    ],
    "griechisch": [
        ("Tsatsiki mit Brot", "", "vg", "G,M", 5.50),
        ("Gigantes", "Riesenbohnen in Tomatensoße", "v", "SL", 7.50),
        ("Bauernsalat", "mit Schafskäse", "vg", "M", 10.50),
        ("Spanakopita", "Spinat-Blätterteig", "vg", "G,E,M", 9.90),
        ("Gyros-Teller", "mit Tsatsiki und Pommes", "o", "M", 15.90),
        ("Souvlaki", "Schweinespieße mit Reis", "o", "M", 15.50),
        ("Bifteki", "gefüllt mit Schafskäse", "o", "G,E,M", 16.90),
        ("Moussaka", "", "o", "G,E,M", 15.90),
        ("Calamari fritti", "", "o", "W,G", 15.50),
        ("Joghurt mit Honig und Walnüssen", "", "vg", "M,SF", 5.50),
    ],
    "burger": [
        ("Classic Cheeseburger", "", "o", "G,M,E,SE,SS", 12.90),
        ("Bacon Burger", "", "o", "G,M,E,SE,SS", 14.50),
        ("Halloumi Burger", "", "vg", "G,M,E,SS,SE", 13.50),
        ("Vegan Burger", "Erbsenprotein-Patty", "v", "G,SE,SS", 13.90),
        ("Chicken Wings (8 Stück)", "", "o", "SL,SE", 9.90),
        ("Süßkartoffel-Pommes", "", "v", "", 5.50),
        ("Pommes", "", "v", "", 4.00),
        ("Onion Rings", "", "vg", "G,M,E", 5.50),
        ("Caesar Salad mit Hähnchen", "", "o", "E,F,M,G,SE", 12.50),
        ("Brownie mit Vanilleeis", "", "vg", "G,E,M,SF", 6.50),
    ],
    "mexikanisch": [
        ("Nachos mit Käse und Salsa", "", "vg", "M", 8.90),
        ("Chili con Carne", "", "o", "SL", 12.90),
        ("Chili sin Carne", "", "v", "SL", 11.90),
        ("Burrito mit Rind", "", "o", "G,M", 13.90),
        ("Burrito mit Bohnen", "vegan", "v", "G", 12.50),
        ("Quesadilla mit Hähnchen", "", "o", "G,M", 12.90),
        ("Tacos al Pastor (3 Stück)", "Maistortillas", "o", "", 11.90),
        ("Enchiladas mit Käse", "", "vg", "G,M", 13.50),
        ("Churros mit Schokoladensoße", "", "vg", "G,E,M", 5.90),
    ],
    "spanisch": [
        ("Patatas Bravas", "mit Aioli", "vg", "E", 6.50),
        ("Pimientos de Padrón", "", "v", "", 6.50),
        ("Tortilla Española", "", "vg", "E", 6.90),
        ("Gambas al Ajillo", "", "o", "K", 12.50),
        ("Albóndigas", "Fleischbällchen in Tomatensoße", "o", "G,E,SL", 8.50),
        ("Jamón Serrano", "", "o", "", 9.50),
        ("Paella Valenciana", "pro Person", "o", "K,W,SL", 19.50),
        ("Crema Catalana", "", "vg", "E,M", 5.50),
    ],
    "franzoesisch": [
        ("Zwiebelsuppe gratiniert", "", "vg", "G,M,SL", 7.90),
        ("Quiche Lorraine", "mit Salat", "o", "G,E,M", 11.50),
        ("Croque Monsieur", "", "o", "G,M,SE", 9.50),
        ("Ratatouille", "", "v", "", 14.50),
        ("Coq au Vin", "", "o", "SL,SU", 22.50),
        ("Crêpe Suzette", "", "vg", "G,E,M", 7.50),
        ("Crème brûlée", "", "vg", "E,M", 6.90),
    ],
}

# Küche, die das Restaurant bekommt, wenn OSM keine (brauchbare) liefert
KUECHE_JE_ART = {
    "asia": "vietnamesisch", "sushi": "japanisch", "indisch": "indisch", "italienisch": "italienisch",
    "deutsch": "deutsch", "imbiss": "deutsch", "tuerkisch": "tuerkisch", "griechisch": "griechisch",
    "burger": "amerikanisch", "mexikanisch": "mexikanisch", "spanisch": "spanisch",
    "franzoesisch": "franzoesisch", "cafe": "sonstige", "eiscafe": "sonstige",
}

# Küche aus OSM → Art der Speisekarte
ART_JE_KUECHE = {
    "vietnamesisch": "asia", "chinesisch": "asia", "thailaendisch": "asia", "japanisch": "sushi",
    "indisch": "indisch", "italienisch": "italienisch", "deutsch": "deutsch", "tuerkisch": "tuerkisch",
    "griechisch": "griechisch", "amerikanisch": "burger", "mexikanisch": "mexikanisch",
    "spanisch": "spanisch", "franzoesisch": "franzoesisch",
}

# Wortteile im Namen → Art (erste passende Regel gewinnt; Wörter bis 3 Zeichen nur am Wortanfang)
REGELN = [
    ("eiscafe", ("eiscafe", "eiscafé", "eisdiele", "gelato", "gelateria", "eis ", "eiszeit")),
    ("cafe", ("café", "cafe", "caffè", "caffe", "coffee", "kaffee", "konditorei", "bäckerei", "baeckerei",
              "backhaus", "bakery", "rösterei", "espresso", "tea room", "teestube", "doppio")),
    ("sushi", ("sushi", "ramen", "japan", "izakaya")),
    ("asia", ("asia", "china", "wok", "thai", "saigon", "pho ", "bao ", "mekong", "hanoi", "bangkok", "noodle",
              "dim sum", "mộc", "viet")),
    ("indisch", ("india", "indisch", "tandoori", "masala", "taj ", "bombay", "delhi", "nepal")),
    ("tuerkisch", ("kebab", "kebap", "döner", "doner", "falafel", "istanbul", "anatol", "bosporus", "beyzade",
                   "kervan", "sultan", "shawarma", "levante", "libanon", "cèdre", "sindbad")),
    ("italienisch", ("pizz", "trattoria", "osteria", "ristorante", "pasta", "napoli", "bella", "dolce", "paradiso", "il ",
                     "la ", "da ", "mamma", "pomodoro", "boccone", "divino")),
    ("griechisch", ("taverna", "tavernaa", "hellas", "olymp", "akropolis", "mykonos", "zorbas", "athen",
                    "santorini", "kreta", "rhodos")),
    ("burger", ("burger", "chicken", "wings", "diner", "steak")),
    ("mexikanisch", ("taco", "burrito", "cantina", "mexi", "tex-mex")),
    ("spanisch", ("tapas", "bodega", "terraza", "latin", "españa", "espana")),
    ("franzoesisch", ("crêpe", "crepe", "brasserie", "bistrot", "paris", "elsass")),
    ("imbiss", ("imbiss", "grill", "snack", "wurst", "fast food", "kiosk")),
]


def _passt(wort, name):
    if len(wort.strip()) <= 3:
        return re.search(r"(^|[^\w])" + re.escape(wort), name) is not None
    return wort in name


def art_bestimmen(kuechen, name):
    """Art der Speisekarte aus den (von OSM übernommenen) Küchen und dem Namen.

    Cafés (am Namen erkannt) bekommen nur Kaffee und Kuchen, auch wenn OSM eine Küche angibt.
    """
    name = f"{(name or '').lower()} "
    for art in ("eiscafe", "cafe"):
        if any(_passt(w, name) for w in dict(REGELN)[art]):
            return art
    for kueche in kuechen or []:
        if kueche in ART_JE_KUECHE:
            return "imbiss" if kueche == "deutsch" and _passt("imbiss", name) else ART_JE_KUECHE[kueche]
    for art, woerter in REGELN:
        if any(_passt(w, name) for w in woerter):
            return art
    return "deutsch"


# Öffnungszeiten je Art: Liste von (Tage 0=Mo…6=So, von, bis); „bis“ vor „von“ = endet am Folgetag
OEFFNUNGSZEITEN = {
    "cafe": [((0, 1, 2, 3, 4, 5), "08:00", "18:00"), ((6,), "09:00", "18:00")],
    "eiscafe": [((0, 1, 2, 3, 4, 5, 6), "11:00", "22:00")],
    "imbiss": [((0, 1, 2, 3), "11:00", "22:00"), ((4, 5), "11:00", "02:00"), ((6,), "12:00", "22:00")],
    "tuerkisch": [((0, 1, 2, 3, 6), "10:30", "23:00"), ((4, 5), "10:30", "03:00")],
    "burger": [((0, 1, 2, 3, 4, 5, 6), "11:30", "22:30")],
    "asia": [((1, 2, 3, 4, 5, 6), "11:30", "14:30"), ((1, 2, 3, 4, 5, 6), "17:30", "22:00")],
    "sushi": [((0, 1, 2, 3, 4, 5), "11:30", "14:30"), ((0, 1, 2, 3, 4, 5, 6), "17:30", "22:00")],
    "standard": [((1, 2, 3, 4, 5, 6), "11:30", "14:00"), ((1, 2, 3, 4, 5, 6), "17:30", "22:30")],
}

PREISNIVEAU_JE_ART = {
    "cafe": ("guenstig", "mittel"), "eiscafe": ("guenstig", "mittel"), "imbiss": ("guenstig",),
    "tuerkisch": ("guenstig",), "burger": ("mittel",), "asia": ("guenstig", "mittel"),
    "sushi": ("mittel", "teuer"), "indisch": ("mittel",), "italienisch": ("guenstig", "mittel", "teuer"),
    "deutsch": ("mittel", "teuer"), "griechisch": ("mittel",), "mexikanisch": ("mittel",),
    "spanisch": ("mittel", "teuer"), "franzoesisch": ("teuer", "sehr_teuer"),
}
PREISFAKTOR = {"guenstig": 0.85, "mittel": 1.0, "teuer": 1.25, "sehr_teuer": 1.6}

VORNAMEN = ["Anna", "Marco", "Mehmet", "Linh", "Giorgos", "Sabine", "Thomas", "Aylin", "Hiroshi", "Priya",
            "Lukas", "Elena", "Minh", "Carmen", "Jonas", "Fatma", "Wei", "Sofia", "Andreas", "Nikolaos",
            "Julia", "Raj", "Pierre", "Lea", "Kemal", "Mai", "Stefan", "Laura", "Diego", "Yuki"]
NACHNAMEN = ["Müller", "Rossi", "Yılmaz", "Nguyen", "Papadopoulos", "Schmid", "Weber", "Demir", "Tanaka",
             "Sharma", "Bauer", "Romano", "Tran", "García", "Fischer", "Kaya", "Wang", "Ferrari", "Hofmann",
             "Georgiou", "Keller", "Patel", "Dubois", "Wagner", "Öztürk", "Pham", "Maier", "Huber", "López", "Sato"]
