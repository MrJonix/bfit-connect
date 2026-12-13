#!/usr/bin/env python3
"""Legt die 10 P2-Messziele im app-Container an und gibt die Weg-URLs aus (nur Standardbibliothek).

Start ist der Bahnhof Konstanz (47.6586, 9.1772). Beispiel:
    python3 scripts/messen.py $(python3 scripts/p2_ziele.py --art zu_fuss --als-argumente) \\
        -n 200 --warmup 10 --name P2_fuss
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlencode

BAHNHOF = (47.6586, 9.1772)
WURZEL = Path(__file__).resolve().parent.parent


def ziele_anlegen():
    """Ruft den Management-Befehl p2_ziele im laufenden app-Container auf."""
    ausgabe = subprocess.run(
        ["docker", "compose", "exec", "-T", "app", "python", "manage.py", "p2_ziele"],
        cwd=WURZEL, check=True, capture_output=True, text=True,
    ).stdout
    return json.loads(ausgabe.strip().splitlines()[-1])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--basis", default="http://localhost:8000/api/weg")
    parser.add_argument("--art", choices=["zu_fuss", "mit_fahrzeug"], default="zu_fuss")
    parser.add_argument("--als-argumente", action="store_true", help="als --url-Argumente für messen.py")
    parser.add_argument("--liste", action="store_true", help="Ziele lesbar auf stderr ausgeben")
    args = parser.parse_args()

    ziele = ziele_anlegen()
    for z in ziele:
        if args.liste:
            print(f"{z['restaurant_id']:>6}  {z['lat']:.4f} {z['lon']:.4f}  {z['name']}", file=sys.stderr)
        url = f"{args.basis}?" + urlencode({
            "start_lat": BAHNHOF[0], "start_lon": BAHNHOF[1], "restaurant_id": z["restaurant_id"], "art": args.art,
        })
        print(f"--url {url}" if args.als_argumente else url)


if __name__ == "__main__":
    main()
