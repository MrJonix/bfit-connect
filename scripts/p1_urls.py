#!/usr/bin/env python3
"""Erzeugt reproduzierbare Such-URLs für die P1-Messung (nur Standardbibliothek).

Gefiltert (Standard): 20 zufällige Standorte im Stadtgebiet Konstanz, umkreis=5000,
ernaehrungsform=vegan, ohne_allergene=milch.
Worst Case (--worstcase): ohne Filter, umkreis=5000 am Zentrum.

Verwendung mit dem Messskript:
    python3 scripts/messen.py $(python3 scripts/p1_urls.py --als-argumente) -n 200 --warmup 10 --name P1_gefiltert
"""
import argparse
import random
from urllib.parse import urlencode

LAT_BEREICH = (47.65, 47.70)
LON_BEREICH = (9.14, 9.20)
ZENTRUM = (47.6603, 9.1758)


def gefilterte_urls(basis, anzahl, seed):
    rng = random.Random(seed)
    urls = []
    for _ in range(anzahl):
        lat = round(rng.uniform(*LAT_BEREICH), 6)
        lon = round(rng.uniform(*LON_BEREICH), 6)
        urls.append(f"{basis}?" + urlencode({
            "lat": lat, "lon": lon, "umkreis": 5000, "ernaehrungsform": "vegan", "ohne_allergene": "milch",
        }))
    return urls


def worstcase_url(basis):
    return f"{basis}?" + urlencode({"lat": ZENTRUM[0], "lon": ZENTRUM[1], "umkreis": 5000})


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--basis", default="http://localhost:8000/api/suche/")
    parser.add_argument("--anzahl", type=int, default=20)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--worstcase", action="store_true", help="nur die Worst-Case-URL ausgeben")
    parser.add_argument("--als-argumente", action="store_true", help="als --url-Argumente für messen.py")
    args = parser.parse_args()

    urls = [worstcase_url(args.basis)] if args.worstcase else gefilterte_urls(args.basis, args.anzahl, args.seed)
    for url in urls:
        print(f"--url {url}" if args.als_argumente else url)


if __name__ == "__main__":
    main()
