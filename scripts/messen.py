#!/usr/bin/env python3
"""Messskript für die Antwortzeiten der Prototypen (nur Standardbibliothek).

Beispiel:
    python scripts/messen.py --url "http://localhost:8000/api/health" -n 200 --warmup 10 --name P1

Mehrere --url werden reihum aufgerufen. Ausgabe: Anzahl, Fehler, Median, 95. Perzentil, Maximum (ms).
Zusätzlich: ergebnisse/<name>_<datum-uhrzeit>.json mit Rohwerten und Rechnerinfos.
"""
import argparse
import json
import math
import os
import platform
import shlex
import statistics
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

ERGEBNISSE = Path(__file__).resolve().parent.parent / "ergebnisse"


def anfrage(url, timeout):
    """Führt eine GET-Anfrage aus; liefert (dauer_ms, http_status oder None, fehlertext oder None)."""
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(url, timeout=timeout) as antwort:
            antwort.read()
            status = antwort.status
        fehler = None if 200 <= status < 300 else f"HTTP {status}"
    except urllib.error.HTTPError as e:
        e.read()
        status, fehler = e.code, f"HTTP {e.code}"
    except Exception as e:  # Timeout, Verbindungsfehler …
        status, fehler = None, f"{type(e).__name__}: {e}"
    return (time.perf_counter() - start) * 1000, status, fehler


def perzentil(werte, p):
    """Perzentil nach der Nearest-Rank-Methode."""
    if not werte:
        return None
    sortiert = sorted(werte)
    rang = max(1, math.ceil(p / 100 * len(sortiert)))
    return sortiert[rang - 1]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", action="append", required=True, help="Ziel-URL (mehrfach möglich)")
    parser.add_argument("-n", type=int, default=100, help="Anzahl gemessener Anfragen")
    parser.add_argument("--warmup", type=int, default=5, help="Anfragen vorab, nicht gewertet")
    parser.add_argument("--timeout", type=float, default=10.0, help="Timeout je Anfrage in s")
    parser.add_argument("--name", default="messung", help="Name der Messung (z. B. P1)")
    args = parser.parse_args(argv)

    urls = args.url
    for i in range(args.warmup):
        anfrage(urls[i % len(urls)], args.timeout)

    messungen = []
    for i in range(args.n):
        url = urls[i % len(urls)]
        dauer, status, fehler = anfrage(url, args.timeout)
        messungen.append({"url": url, "ms": round(dauer, 3), "status": status, "fehler": fehler})

    ok = [m["ms"] for m in messungen if m["fehler"] is None]
    fehler = len(messungen) - len(ok)
    zusammenfassung = {
        "anzahl": len(messungen),
        "fehler": fehler,
        "median_ms": round(statistics.median(ok), 2) if ok else None,
        "p95_ms": round(perzentil(ok, 95), 2) if ok else None,
        "max_ms": round(max(ok), 2) if ok else None,
    }

    print(f"Messung {args.name}: {len(urls)} URL(s), {args.n} Anfragen, {args.warmup} Warm-up")
    print(f"  Anzahl:    {zusammenfassung['anzahl']}")
    print(f"  Fehler:    {zusammenfassung['fehler']}")
    for schluessel, text in (("median_ms", "Median"), ("p95_ms", "95. Pz."), ("max_ms", "Maximum")):
        wert = zusammenfassung[schluessel]
        print(f"  {text + ':':10} {'–' if wert is None else f'{wert:.2f} ms'}")

    jetzt = datetime.now().astimezone()
    ERGEBNISSE.mkdir(exist_ok=True)
    datei = ERGEBNISSE / f"{args.name}_{jetzt:%Y-%m-%d_%H-%M-%S}.json"
    datei.write_text(json.dumps({
        "name": args.name,
        "zeitstempel": jetzt.isoformat(),
        "kommandozeile": " ".join(shlex.quote(a) for a in [sys.executable] + sys.argv),
        "parameter": {"urls": urls, "n": args.n, "warmup": args.warmup, "timeout_s": args.timeout},
        "rechner": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "processor": platform.processor(),
            "python": platform.python_version(),
            "cpu_anzahl": os.cpu_count(),
        },
        "zusammenfassung": zusammenfassung,
        "messungen": messungen,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Gespeichert: {datei}")
    return 0 if fehler == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
