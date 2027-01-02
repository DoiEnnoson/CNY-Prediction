#!/usr/bin/env python3
"""
03_website.py — Generate docs/index.html from data/signal.csv.

Run after 01_daily.py:
  python scripts/03_website.py
"""

import bisect
import csv
import datetime
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).parent.parent
DATA = ROOT / "data"
DOCS = ROOT / "docs"

SIGNAL_CSV    = DATA / "signal.csv"
SIG_BER_CSV   = DATA / "signal_bereinigt.csv"
INDEX_HTML    = DOCS / "index.html"
METHOD_MD     = ROOT / "METHOD.md"
TEMPLATE_HTML = ROOT / "scripts" / "templates" / "index.html"

LOOKBACK_DAYS   = 364
FALLBACK_DAYS   = 28
MIN_GROUP_FIRMS = 5
SIGNAL_START    = datetime.date(2019, 1, 1)
ABSCHLAEGE_CSV  = DATA / "abschlaege.csv"
PAIRS_CSV       = ROOT / "config" / "pairs_all.csv"


def load_signal():
    rows = []
    with open(SIGNAL_CSV, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if not r["signal_erw"]:
                continue
            rows.append(r)
    return rows


def compute_hit_rate(rows, start_year=2022):
    """Percent of resolved signals since start_year where direction matched actual CNY change.

    Resolved = zieldatum <= last date in signal.csv.
    Fallback: rate at zieldatum, else last available up to 10 days before. Never after.
    """
    by_date = {r["date"]: float(r["usdcny"]) for r in rows}
    max_date = max(by_date) if by_date else ""
    hits = total = 0
    for r in rows:
        if int(r["date"][:4]) < start_year:
            continue
        if not r.get("signal_erw"):
            continue
        sig = float(r["signal_erw"])
        zd = r["zieldatum"]
        if zd > max_date:
            continue
        cny_target = by_date.get(zd)
        if cny_target is None:
            base = datetime.date.fromisoformat(zd)
            for off in range(1, 11):
                v = by_date.get((base - datetime.timedelta(days=off)).isoformat())
                if v is not None:
                    cny_target = v
                    break
        if cny_target is None:
            continue
        cny_now = float(r["usdcny"])
        actual = -(cny_target / cny_now - 1) * 100
        if (sig > 0 and actual > 0) or (sig < 0 and actual < 0):
            hits += 1
        total += 1
    return round(hits / total * 100) if total else None


def load_signal_bereinigt():
    rows = []
    if not SIG_BER_CSV.exists():
        return rows
    with open(SIG_BER_CSV, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r.get("signal_bereinigt"):
                rows.append(r)
    return rows


def compute_group_signals(signal_rows):
    """Compute sector/orientation signals for each signal date (Erweitert firms only).

    Returns dict: group_key → [{x, y, n, sd}, ...] with y=None where < MIN_GROUP_FIRMS.
    Safe: any exception returns {} so the daily run is never blocked.
    """
    import sys
    try:
        if not ABSCHLAEGE_CSV.exists() or not PAIRS_CSV.exists():
            return {}

        SEKTOR_MAP = {
            "Finanzen":                      "financials",
            "Energie und Rohstoffe":         "energy",
            "Industrie, Bau und Immobilien": "industrials",
            "Verkehr und Versorger":         "transport",
            "Konsum und Autos":              "consumer",
            "Gesundheit":                    "health",
            "Technologie und Telekom":       "technology",
        }
        AUSRICHTUNG_MAP = {
            "Exportorientiert": "export",
            "Gemischt":         "mixed",
            "Binnenmarkt":      "domestic",
        }
        SEKTOR_KEYS = set(SEKTOR_MAP.values())

        firm_sektor      = {}
        firm_ausrichtung = {}
        sektor_firms     = defaultdict(set)
        ausrichtung_firms = defaultdict(set)
        with open(PAIRS_CSV, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["Gruppe"] != "Erweitert":
                    continue
                h = r["H-Nummer"]
                s = SEKTOR_MAP.get(r["Branche"])
                a = AUSRICHTUNG_MAP.get(r["Ausrichtung"])
                if s:
                    firm_sektor[h] = s
                    sektor_firms[s].add(h)
                if a:
                    firm_ausrichtung[h] = a
                    ausrichtung_firms[a].add(h)

        all_h = set(firm_sektor) | set(firm_ausrichtung)

        hist_dates_map = defaultdict(list)
        hist_vals_map  = defaultdict(list)
        date_h_map     = defaultdict(dict)

        with open(ABSCHLAEGE_CSV, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                h = row["h_code"]
                if h not in all_h:
                    continue
                dt = datetime.date.fromisoformat(row["date"])
                D  = float(row["D"])
                hist_dates_map[h].append(dt)
                hist_vals_map[h].append(D)
                date_h_map[row["date"]][h] = D

        for h in list(hist_dates_map):
            paired = sorted(zip(hist_dates_map[h], hist_vals_map[h]))
            hist_dates_map[h] = [p[0] for p in paired]
            hist_vals_map[h]  = [p[1] for p in paired]

        def get_prior_h(h_code, today):
            dates = hist_dates_map.get(h_code)
            if not dates:
                return None
            target = today - datetime.timedelta(days=LOOKBACK_DAYS)
            i = bisect.bisect_right(dates, target) - 1
            if i < 0:
                return None
            gap = (target - dates[i]).days
            return hist_vals_map[h_code][i] if gap <= FALLBACK_DAYS else None

        all_keys = list(SEKTOR_MAP.values()) + list(AUSRICHTUNG_MAP.values())
        results = {k: [] for k in all_keys}

        for r in signal_rows:
            if not r.get("signal_erw"):
                continue
            sig_date  = r["date"]
            zieldatum = r["zieldatum"]
            today     = datetime.date.fromisoformat(sig_date)
            today_map = date_h_map.get(sig_date, {})

            for key in all_keys:
                if key in SEKTOR_KEYS:
                    group_h = sektor_firms[key] & today_map.keys()
                else:
                    group_h = ausrichtung_firms[key] & today_map.keys()

                changes = []
                for h in group_h:
                    prior = get_prior_h(h, today)
                    if prior is not None:
                        changes.append((today_map[h] - prior) * 100)

                if len(changes) >= MIN_GROUP_FIRMS:
                    results[key].append({"x": zieldatum,
                                         "y": round(sum(changes) / len(changes), 3),
                                         "n": len(changes), "sd": sig_date})
                else:
                    results[key].append({"x": zieldatum, "y": None,
                                         "n": 0, "sd": sig_date})

        return results

    except Exception as exc:
        print(f"WARNING: group signals failed — {exc}", file=sys.stderr)
        return {}


def build_data(rows, ber_rows=None):
    by_date = {r["date"]: float(r["usdcny"]) for r in rows}

    red   = []
    black = []
    first_live = None

    stufe_labels = {2: "Much stronger", 1: "Stronger", 0: "Neutral",
                    -1: "Weaker", -2: "Much weaker"}

    for r in rows:
        sig_date  = r["date"]
        zieldatum = r["zieldatum"]
        sig_val   = float(r["signal_erw"])
        stufe     = int(r["stufe"])
        usdcny    = float(r["usdcny"])
        art       = r["art"]

        if art == "live" and first_live is None:
            first_live = zieldatum

        red.append({
            "x":    zieldatum,
            "y":    round(sig_val, 3),
            "sd":   sig_date,
            "sl":   stufe_labels.get(stufe, ""),
            "st":   stufe,
            "cx":   str(usdcny),
            "live": art == "live",
        })

        prior_dt = (datetime.date.fromisoformat(sig_date)
                    - datetime.timedelta(days=LOOKBACK_DAYS)).isoformat()
        prior_cny = by_date.get(prior_dt)
        if prior_cny is None:
            for off in range(1, 29):  # backwards only — never a later rate
                d2 = (datetime.date.fromisoformat(sig_date)
                      - datetime.timedelta(days=LOOKBACK_DAYS + off))
                v2 = by_date.get(d2.isoformat())
                if v2 is not None:
                    prior_cny = v2
                    break

        if prior_cny is not None and prior_cny > 0:
            actual = -(usdcny / prior_cny - 1) * 100
            black.append({
                "x":  sig_date,
                "y":  round(actual, 3),
                "cx": str(usdcny),
                "cp": str(round(prior_cny, 4)),
            })

    teal = []
    for r in (ber_rows or []):
        teal.append({
            "x":    r["zieldatum"],
            "y":    round(float(r["signal_bereinigt"]), 3),
            "sd":   r["date"],
            "ay":   round(float(r["anteil_yuan"]), 3),
            "live": r["art"] == "live",
        })

    return {"red": red, "black": black, "teal": teal, "first_live": first_live}


def latest_signal(rows):
    for r in reversed(rows):
        if r["signal_erw"]:
            dt = datetime.date.fromisoformat(r["date"])
            zt = datetime.date.fromisoformat(r["zieldatum"])
            return {
                "signal":  float(r["signal_erw"]),
                "stufe":   int(r["stufe"]),
                "sd":      dt.strftime("%-d %b %Y").upper(),
                "zd":      zt.strftime("%-d %b %Y").upper(),
                "usdcny":  r["usdcny"],
            }
    return None


def _shift_headings(html):
    """Shift h1→h2 and h2→h3 so Method headings fit the page hierarchy."""
    html = re.sub(r'<(/?)h2', r'<\1h3', html)
    html = re.sub(r'<(/?)h1', r'<\1h2', html)
    return html


def build_html(latest, graph_data):
    template  = TEMPLATE_HTML.read_text(encoding="utf-8")
    today_iso = datetime.date.today().isoformat()

    method_body = ""
    if METHOD_MD.exists():
        try:
            import markdown as md
            raw = md.markdown(
                METHOD_MD.read_text(encoding="utf-8"),
                extensions=["tables", "sane_lists"],
            )
            method_body = _shift_headings(raw)
        except Exception as exc:
            print(f"WARNING: method conversion failed — {exc}")

    data_json = json.dumps({"latest": latest, "graph": graph_data},
                           separators=(",", ":"))
    return (template
            .replace("__DATA_JSON__",   data_json)
            .replace("__TODAY_ISO__",   today_iso)
            .replace("__METHOD_HTML__", method_body))


def main():
    rows = load_signal()
    if not rows:
        print("No signal data found.")
        return

    ber_rows = load_signal_bereinigt()
    lat      = latest_signal(rows)
    hit      = compute_hit_rate(rows)
    if lat and hit is not None:
        lat["hit2022"] = hit
    gdata    = build_data(rows, ber_rows)
    groups   = compute_group_signals(rows)
    if groups:
        gdata["groups"] = groups
    html     = build_html(lat, gdata)

    DOCS.mkdir(exist_ok=True)
    INDEX_HTML.write_text(html, encoding="utf-8")
    print(f"Written: {INDEX_HTML}  ({len(html):,} chars)")
    print(f"Latest: {lat['sd']}  signal={lat['signal']:+.3f} PP  stufe={lat['stufe']}")
    print(f"Red points: {len(gdata['red'])}  Black points: {len(gdata['black'])}  "
          f"Teal points: {len(gdata['teal'])}")


if __name__ == "__main__":
    main()
