#!/usr/bin/env python3
"""
05_spur2_pruefung.py — Spur 2 Prüfung: US-Zinsen (DGS2) und PBoC-Fixing.

Regressionstest ob Bausteine 2 und 3 den Abschlag erklären.

Datenbasis:
  discounts_all.csv (Eichler-Test, Erweitert, Jan 2015 bis Dez 2026)
  DGS2 von FRED (2-Jahres-US-Staatsanleihe)
  CPR aus CPR_SIGNAL/data/cpr.csv

Methode:
  y = ln(1+D) - ln(q)  [reines Kursverhältnis in Landeswährung]
  Schritte von 4 Wochen, ohne Überlappung.
  Abhängige Variable: Median der Δy über alle Firmen am jeweiligen Schritt.
  OLS mit Newey-West SE (3 Lags).

  Solo DGS2, Solo PBoC, dann gemeinsam.

Bestehens-Kriterien (alle drei müssen erfüllt sein):
  1. Vorzeichen negativ — Einzel- und gemeinsame Rechnung
  2. |t| >= 2 — beide Rechnungen
  3. Vorzeichen gleich in beiden Hälften (2015–2020, 2021–2026)

Output:
  reports/SPUR2_PRUEFUNG.md

Aufruf:
  python3 scripts/05_spur2_pruefung.py
  python3 scripts/05_spur2_pruefung.py --eichler /path/to/Eichler-Test
  python3 scripts/05_spur2_pruefung.py --cpr /path/to/CPR_SIGNAL
"""

import argparse
import csv
import datetime
import math
import sys
import time
import urllib.request
from collections import defaultdict
from io import StringIO
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

ROOT   = Path(__file__).parent.parent
CONFIG = ROOT / "config"
DATA   = ROOT / "data"
REPORT = ROOT / "reports" / "SPUR2_PRUEFUNG.md"

DISC_START = datetime.date(2015, 1, 1)
DISC_END   = datetime.date(2026, 12, 31)
HALF_CUT   = datetime.date(2021, 1, 1)   # split: [start, half_cut) and [half_cut, end]
STEP_WEEKS = 4
MIN_FIRMS  = 10   # minimum firms per step to include in regression
NW_LAGS    = 3

EXP_SIGN_DGS2 = -1  # DGS2: negative expected (rates up → D falls)
EXP_SIGN_PBOC = -1  # PBoC: negative expected (stronger fix → D falls)


# ── Helpers ────────────────────────────────────────────────────────────────

def load_fred_series(path):
    df = pd.read_csv(path, index_col=0, parse_dates=True)
    df.index = pd.to_datetime(df.index).tz_localize(None)
    s = df.iloc[:, 0].replace(".", pd.NA).dropna().astype(float)
    return {ts.date(): float(v) for ts, v in s.items()}


def fetch_dgs2_fred():
    """Download DGS2 from FRED public CSV."""
    url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS2"
    print("  Fetching DGS2 from FRED...")
    for attempt in range(5):
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                text = r.read().decode("utf-8")
            reader = csv.DictReader(StringIO(text))
            result = {}
            for row in reader:
                d_str = row.get("observation_date") or row.get("DATE")
                v_str = row.get("DGS2") or row.get("VALUE") or "."
                if d_str and v_str != ".":
                    try:
                        result[datetime.date.fromisoformat(d_str)] = float(v_str)
                    except ValueError:
                        pass
            return result
        except Exception as e:
            print(f"    Attempt {attempt + 1}: {e}")
            time.sleep(5 * (attempt + 1))
    return {}


def last_before(series_dict, date):
    """Last value in series_dict strictly before date. Returns (value, date) or (None, None)."""
    candidates = [d for d in series_dict if d < date]
    if not candidates:
        return None, None
    best = max(candidates)
    return series_dict[best], best


def regression_nw(y, x, lags=NW_LAGS):
    """
    OLS regression of y on [constant, x] with Newey-West SE (lags lags).
    Returns (beta, t_value, n_obs) for the x coefficient.
    """
    X = sm.add_constant(x, has_constant="add")
    model = OLS(y, X).fit(cov_type="HAC", cov_kwds={"maxlags": lags, "use_correction": True})
    return float(model.params[1]), float(model.tvalues[1]), len(y)


def check_criteria(label, solo_beta, solo_t, joint_beta, joint_t,
                   half1_sign, half2_sign, expected_sign):
    """
    Returns dict with criterion checks and overall bestanden flag.
    """
    c1_solo  = math.copysign(1, solo_beta)  == expected_sign
    c1_joint = math.copysign(1, joint_beta) == expected_sign
    c2_solo  = abs(solo_t)  >= 2.0
    c2_joint = abs(joint_t) >= 2.0
    c3       = (half1_sign == expected_sign) and (half2_sign == expected_sign)

    bestanden = c1_solo and c1_joint and c2_solo and c2_joint and c3
    return {
        "label":        label,
        "bestanden":    bestanden,
        "c1_sign_solo": c1_solo,
        "c1_sign_joint": c1_joint,
        "c2_t_solo":    c2_solo,
        "c2_t_joint":   c2_joint,
        "c3_both_halves": c3,
        "solo_beta":    solo_beta,
        "solo_t":       solo_t,
        "joint_beta":   joint_beta,
        "joint_t":      joint_t,
        "half1_sign":   half1_sign,
        "half2_sign":   half2_sign,
    }


# ── Regression shorthand (reusing OLS from statsmodels) ───────────────────
from statsmodels.regression.linear_model import OLS


# ── Main ───────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--eichler", default=str(Path.home() / "Documents/GitHub/Eichler-Test"))
    ap.add_argument("--cpr",     default=str(Path.home() / "Documents/GitHub/CPR_SIGNAL"))
    args = ap.parse_args()

    eichler  = Path(args.eichler)
    cpr_root = Path(args.cpr)
    raw_root = eichler / "data" / "raw"
    disc_all = eichler / "data" / "processed" / "discounts_all.csv"
    cpr_csv  = cpr_root / "data" / "cpr.csv"

    print(f"=== 05_spur2_pruefung.py ===\n")

    # ── FRED FX-Zeitreihen ─────────────────────────────────────────────────
    print("Loading FRED FX series...")
    fx_cny = load_fred_series(raw_root / "fred_cny_usd.csv")
    fx_hkd = load_fred_series(raw_root / "fred_hkd_usd.csv")
    # Supplement with signal.csv for post-FRED dates
    with open(DATA / "signal.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = datetime.date.fromisoformat(r["date"])
            if d not in fx_cny and r.get("usdcny"):
                fx_cny[d] = float(r["usdcny"])
            if d not in fx_hkd and r.get("usdhkd"):
                fx_hkd[d] = float(r["usdhkd"])
    print(f"  CNY: {min(fx_cny)} to {max(fx_cny)}")
    print(f"  HKD: {min(fx_hkd)} to {max(fx_hkd)}")

    # ── DGS2 laden ────────────────────────────────────────────────────────
    print("\nLoading DGS2 (US 2Y yield)...")
    dgs2 = fetch_dgs2_fred()
    if not dgs2:
        print("ERROR: DGS2 data not available. Aborting.")
        sys.exit(1)
    print(f"  DGS2: {min(dgs2)} to {max(dgs2)} ({len(dgs2)} dates)")

    # ── CPR laden ─────────────────────────────────────────────────────────
    print("\nLoading CPR (PBoC fixing)...")
    cpr = {}
    with open(cpr_csv, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            cpr[datetime.date.fromisoformat(r["date"])] = float(r["fixing"])
    print(f"  CPR: {min(cpr)} to {max(cpr)} ({len(cpr)} dates)")

    # ── Erweitert-Gruppe laden ─────────────────────────────────────────────
    print("\nLoading pairs_all.csv...")
    pairs_df = pd.read_csv(CONFIG / "pairs_all.csv", dtype=str)
    pairs_df = pairs_df[pairs_df["Enddatum"].fillna("") == ""]
    erweitert = {r["H-Nummer"].zfill(5) for _, r in pairs_df.iterrows()
                 if r["Gruppe"] == "Erweitert"}
    fin_immo  = {r["H-Nummer"].zfill(5) for _, r in pairs_df.iterrows()
                 if r["Gruppe"] == "Erweitert"
                 and ("Finanz" in r["Branche"] or "Immobil" in r["Branche"])}
    andere    = erweitert - fin_immo
    print(f"  Erweitert: {len(erweitert)}, Finanz+Immobilien: {len(fin_immo)}, "
          f"Rest: {len(andere)}")

    # ── discounts_all.csv laden ────────────────────────────────────────────
    print("\nLoading discounts_all.csv...")
    raw_disc = defaultdict(dict)  # {date: {h_code: D}}
    with open(disc_all, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            d = datetime.date.fromisoformat(row["date"])
            if d < DISC_START or d > DISC_END:
                continue
            h = row["h_code"].zfill(5) if row["h_code"].isdigit() else row["h_code"]
            if h not in erweitert:
                continue
            raw_disc[d][h] = float(row["D"])
    dates_all = sorted(raw_disc)
    print(f"  {sum(len(v) for v in raw_disc.values())} rows, "
          f"{len(dates_all)} weekly dates")

    # ── q und y berechnen ─────────────────────────────────────────────────
    print("\nComputing y = ln(1+D) - ln(q) per firm per week...")
    y_data = {}  # {date: {h_code: y}}

    n_no_fx = 0
    for d in dates_all:
        cny_v, _ = None, None
        for delta in range(4):
            c = fx_cny.get(d - datetime.timedelta(days=delta))
            h_val = fx_hkd.get(d - datetime.timedelta(days=delta))
            if c is not None and h_val is not None:
                cny_v, hkd_v = c, h_val
                break
        if cny_v is None:
            n_no_fx += 1
            continue
        q = cny_v / hkd_v
        ln_q = math.log(q)
        y_data[d] = {}
        for h, D in raw_disc[d].items():
            if D <= -1:
                continue
            y_data[d][h] = math.log(1 + D) - ln_q

    print(f"  y computed for {len(y_data)} dates ({n_no_fx} dates skipped: no FX)")

    # ── Jeden Wert seiner Kalenderwoche zuordnen (Mittwoch als Wochendatum) ──
    def canonical_wed(d):
        return d + datetime.timedelta(days=2 - d.weekday())

    print("\nMapping dates to canonical Wednesdays...")
    week_y = {}  # {canonical_wednesday: (actual_date, {h_code: y})}
    for d in sorted(y_data):
        if len(y_data[d]) < MIN_FIRMS:
            continue
        wed = canonical_wed(d)
        if wed not in week_y:
            week_y[wed] = (d, y_data[d])
        else:
            existing_d, existing_firms = week_y[wed]
            # Prefer actual Wednesday; otherwise the date with more firms
            if d.weekday() == 2:
                week_y[wed] = (d, y_data[d])
            elif existing_d.weekday() != 2 and len(y_data[d]) > len(existing_firms):
                week_y[wed] = (d, y_data[d])

    week_y_flat = {wed: firms for wed, (_, firms) in week_y.items()}
    wednesdays  = sorted(week_y_flat)
    print(f"  Canonical Wednesdays with >= {MIN_FIRMS} firms: {len(wednesdays)}")

    # ── Feste 28-Tage-Schritte ────────────────────────────────────────────
    # Schritte auf feste Kalenderdaten: Mittwoch W → W+28; fehlt W+28, entfällt.
    print(f"\nBuilding fixed 28-day steps...")
    steps = []
    current = wednesdays[0]
    last_w  = wednesdays[-1]
    while current + datetime.timedelta(days=28) <= last_w:
        next_w = current + datetime.timedelta(days=28)
        if next_w in week_y_flat:
            steps.append((current, next_w))
        current = next_w
    print(f"  {len(steps)} fixed 28-day steps")

    # ── Measures vorbereiten ───────────────────────────────────────────────
    def get_dgs2(d):
        """Last DGS2 value strictly before d."""
        v, _ = last_before(dgs2, d)
        return v

    def get_gap(d):
        """Lücke = ln(USDCNY yesterday) - ln(CPR today), or None."""
        cpr_v = cpr.get(d)
        if cpr_v is None:
            # Try 1 day back (CPR may be published next morning)
            cpr_v = cpr.get(d - datetime.timedelta(days=1))
        if cpr_v is None:
            return None
        cny_v, _ = last_before(fx_cny, d)  # strictly before d = "yesterday"
        if cny_v is None:
            return None
        return math.log(cny_v) - math.log(cpr_v)

    # ── Datenpunkte je Schritt berechnen ───────────────────────────────────
    print("Computing step data (Δy median, ΔDGS2, ΔGap)...")

    step_data = []
    n_skip = 0

    for d_start, d_end in steps:
        y_start = week_y_flat.get(d_start, {})
        y_end   = week_y_flat.get(d_end, {})

        # Firms present at both dates (Erweitert only)
        common = set(y_start) & set(y_end)
        if len(common) < MIN_FIRMS:
            n_skip += 1
            continue

        # Median of Δy
        delta_y = [y_end[h] - y_start[h] for h in common]
        med_dy  = float(np.median(delta_y))

        # DGS2 change
        dgs2_start = get_dgs2(d_start)
        dgs2_end   = get_dgs2(d_end)
        delta_dgs2 = (dgs2_end - dgs2_start) if (dgs2_start is not None and dgs2_end is not None) else None

        # PBoC gap change
        gap_start = get_gap(d_start)
        gap_end   = get_gap(d_end)
        delta_gap = (gap_end - gap_start) if (gap_start is not None and gap_end is not None) else None

        step_data.append({
            "date_start": d_start,
            "date_end":   d_end,
            "n_firms":    len(common),
            "med_dy":     med_dy,
            "delta_dgs2": delta_dgs2,
            "delta_gap":  delta_gap,
        })

    print(f"  {len(step_data)} usable steps ({n_skip} skipped: < {MIN_FIRMS} firms)")

    # ── Regressions-Datenpunkte zusammenstellen ────────────────────────────
    # Only steps with both measures available
    def collect(steps_subset, require_dgs2=True, require_gap=True):
        y_vec, dgs2_vec, gap_vec = [], [], []
        dates_used = []
        for s in steps_subset:
            has_dgs2 = s["delta_dgs2"] is not None
            has_gap  = s["delta_gap"]  is not None
            if require_dgs2 and not has_dgs2:
                continue
            if require_gap and not has_gap:
                continue
            y_vec.append(s["med_dy"])
            dgs2_vec.append(s["delta_dgs2"] if has_dgs2 else np.nan)
            gap_vec.append(s["delta_gap"]   if has_gap  else np.nan)
            dates_used.append(s["date_start"])
        return (np.array(y_vec), np.array(dgs2_vec),
                np.array(gap_vec), dates_used)

    def half_sign(steps_subset, var_key, dep_key="med_dy", cut=HALF_CUT):
        """Coefficient sign in each half via simple OLS (no NW needed for sign check)."""
        h1 = [s for s in steps_subset if s["date_start"] < cut and s[var_key] is not None]
        h2 = [s for s in steps_subset if s["date_start"] >= cut and s[var_key] is not None]
        signs = []
        for half in [h1, h2]:
            if len(half) < 5:
                signs.append(None)
                continue
            y = np.array([s[dep_key] for s in half])
            x = np.array([s[var_key] for s in half])
            X = sm.add_constant(x, has_constant="add")
            m = OLS(y, X).fit()
            signs.append(math.copysign(1, float(m.params[1])))
        return signs  # [sign_half1, sign_half2]

    # ── Gesamtzeitraum (Jan 2015 – Dez 2026) ──────────────────────────────
    print("\n" + "=" * 60)
    print("REGRESSION — Gesamtzeitraum (Jan 2015 – Dez 2026)")
    print("=" * 60)

    # -- Solo DGS2
    y_d, dgs2_v, _, _ = collect(step_data, require_dgs2=True, require_gap=False)
    beta_dgs2_solo, t_dgs2_solo, n_dgs2_solo = regression_nw(y_d, dgs2_v)
    signs_dgs2 = half_sign(step_data, "delta_dgs2")
    print(f"\nBaustein 2 (DGS2) — Solo:")
    print(f"  n={n_dgs2_solo}  beta={beta_dgs2_solo:.4f}  t={t_dgs2_solo:.2f}")
    print(f"  Halves: {signs_dgs2[0]:+.0f} / {signs_dgs2[1]:+.0f}  "
          f"(expected {EXP_SIGN_DGS2:+.0f})")

    # -- Solo PBoC
    y_p, _, gap_v, _ = collect(step_data, require_dgs2=False, require_gap=True)
    beta_gap_solo, t_gap_solo, n_gap_solo = regression_nw(y_p, gap_v)
    signs_gap = half_sign(step_data, "delta_gap")
    print(f"\nBaustein 3 (PBoC) — Solo:")
    print(f"  n={n_gap_solo}  beta={beta_gap_solo:.4f}  t={t_gap_solo:.2f}")
    print(f"  Halves: {signs_gap[0]:+.0f} / {signs_gap[1]:+.0f}  "
          f"(expected {EXP_SIGN_PBOC:+.0f})")

    # -- Joint
    y_j, dgs2_j, gap_j, _ = collect(step_data, require_dgs2=True, require_gap=True)
    X_joint = sm.add_constant(np.column_stack([dgs2_j, gap_j]), has_constant="add")
    m_joint = OLS(y_j, X_joint).fit(cov_type="HAC",
                                     cov_kwds={"maxlags": NW_LAGS, "use_correction": True})
    beta_dgs2_joint, t_dgs2_joint = float(m_joint.params[1]), float(m_joint.tvalues[1])
    beta_gap_joint,  t_gap_joint  = float(m_joint.params[2]), float(m_joint.tvalues[2])
    n_joint = len(y_j)
    print(f"\nGemeinsame Rechnung (n={n_joint}):")
    print(f"  DGS2: beta={beta_dgs2_joint:.4f}  t={t_dgs2_joint:.2f}")
    print(f"  PBoC: beta={beta_gap_joint:.4f}   t={t_gap_joint:.2f}")

    # ── Kriterienprüfung ───────────────────────────────────────────────────
    res_dgs2 = check_criteria(
        "DGS2",
        beta_dgs2_solo, t_dgs2_solo, beta_dgs2_joint, t_dgs2_joint,
        signs_dgs2[0], signs_dgs2[1], EXP_SIGN_DGS2,
    )
    res_gap = check_criteria(
        "PBoC",
        beta_gap_solo, t_gap_solo, beta_gap_joint, t_gap_joint,
        signs_gap[0], signs_gap[1], EXP_SIGN_PBOC,
    )

    print(f"\nDGS2 bestanden: {res_dgs2['bestanden']}")
    print(f"PBoC bestanden:  {res_gap['bestanden']}")

    # ── Finanz+Immobilien-Subtest (nur wenn DGS2 besteht) ─────────────────
    sub_results = {}
    if res_dgs2["bestanden"]:
        print("\n" + "=" * 60)
        print("SUBTEST DGS2: Finanz+Immobilien vs. Rest")
        print("=" * 60)

        for grp_name, grp_set in [("Finanz+Immobilien", fin_immo), ("Rest", andere)]:
            sub_steps = []
            for s in step_data:
                y_start = week_y_flat.get(s["date_start"], {})
                y_end   = week_y_flat.get(s["date_end"], {})
                common_grp = set(y_start) & set(y_end) & grp_set
                if len(common_grp) < 3:
                    continue
                delta_y_grp = [y_end[h] - y_start[h] for h in common_grp]
                med_dy_grp  = float(np.median(delta_y_grp))
                sub_steps.append({**s, "med_dy": med_dy_grp})

            if not sub_steps:
                print(f"  {grp_name}: no data")
                continue

            y_sub, dgs2_sub, _, _ = collect(sub_steps, require_dgs2=True, require_gap=False)
            if len(y_sub) < 10:
                print(f"  {grp_name}: too few steps ({len(y_sub)})")
                continue
            b_sub, t_sub, n_sub = regression_nw(y_sub, dgs2_sub)
            print(f"  {grp_name}: n={n_sub}  beta={b_sub:.4f}  t={t_sub:.2f}")
            sub_results[grp_name] = {"beta": b_sub, "t": t_sub, "n": n_sub}

    # ── Bericht schreiben ──────────────────────────────────────────────────
    print(f"\nWriting {REPORT}...")
    REPORT.parent.mkdir(exist_ok=True)

    def ok(b):
        return "✓" if b else "✗"

    with open(REPORT, "w", encoding="utf-8") as f:
        w = f.write

        w("# Spur 2 Prüfung: Baustein 2 (DGS2) und Baustein 3 (PBoC)\n\n")
        w(f"Stand: {datetime.date.today()}  |  "
          f"Datenbasis: {DISC_START} bis {DISC_END}  |  "
          f"Feste 28-Tage-Schritte  |  Newey-West SE: {NW_LAGS} Lags\n\n")
        w(f"Gesamtschritte (feste 28-Tage-Schritte, kanonische Mittwoche): "
          f"{len(step_data)}\n\n")
        w("**Methodik:** Jeder Wochenwert wird seinem kanonischen Mittwoch "
          "(Mittwoch der ISO-Kalenderwoche) zugeordnet. Schritte sind feste "
          "28-Tage-Intervalle auf dem Kalender. Fehlt ein Mittwoch, "
          "entfällt der Schritt.\n\n")
        w("**Früherer Lauf (positionale Schritte, Läufe mit Ersatztagen):** "
          "DGS2 beta=−0.007, t=−0.42; PBoC beta=−0.553, t=−0.45; "
          "beide nicht bestanden.\n\n")
        w("---\n\n")

        for res, n_solo, n_jnt in [
            (res_dgs2, n_dgs2_solo, n_joint),
            (res_gap, n_gap_solo, n_joint),
        ]:
            lbl = res["label"]
            exp = EXP_SIGN_DGS2 if lbl == "DGS2" else EXP_SIGN_PBOC
            w(f"## Baustein {'2' if lbl == 'DGS2' else '3'}: {lbl}\n\n")
            w(f"**Ergebnis: {'BESTANDEN' if res['bestanden'] else 'NICHT BESTANDEN'}**\n\n")

            if lbl == "DGS2":
                w("Messgröße: FRED DGS2 (2-Jahres-US-Staatsanleihe), "
                  "letzter Wert vor dem Signaltag.\n")
                w(f"Erwartetes Vorzeichen: negativ (Zinsen hoch → D sinkt).\n\n")
            else:
                w("Messgröße: Lücke = ln(USDCNY Vortag) − ln(CPR), "
                  "CPR aus CPR_SIGNAL/data/cpr.csv.\n")
                w("Hinweis: Näherung, lässt Währungskorb außer Acht.\n")
                w(f"Erwartetes Vorzeichen: negativ (CPR stärker → D sinkt).\n\n")

            w(f"| | Solo (n={n_solo}) | Gemeinsam (n={n_jnt}) |\n")
            w("|---|---|---|\n")
            w(f"| Beiwert (beta) | {res['solo_beta']:.4f} | {res['joint_beta']:.4f} |\n")
            w(f"| t-Wert | {res['solo_t']:.2f} | {res['joint_t']:.2f} |\n")
            w(f"| Vorzeichen korrekt | {ok(res['c1_sign_solo'])} | {ok(res['c1_sign_joint'])} |\n")
            w(f"| |t| >= 2 | {ok(res['c2_t_solo'])} | {ok(res['c2_t_joint'])} |\n")

            h1s = res["half1_sign"]
            h2s = res["half2_sign"]
            h1_ok = h1s == exp if h1s is not None else False
            h2_ok = h2s == exp if h2s is not None else False
            w(f"\n**Halbzeit-Robustheit:**\n\n")
            w(f"| Zeitraum | Vorzeichen | Korrekt |\n")
            w("|---|---|---|\n")
            w(f"| 2015–2020 | {'+' if h1s == 1 else ('-' if h1s == -1 else '?')} | {ok(h1_ok)} |\n")
            w(f"| 2021–2026 | {'+' if h2s == 1 else ('-' if h2s == -1 else '?')} | {ok(h2_ok)} |\n")
            w(f"\n**Kriterium 3 (beide Hälften):** {ok(res['c3_both_halves'])}\n\n")
            w("---\n\n")

        if sub_results:
            w("## Subtest DGS2: Finanz+Immobilien vs. Rest\n\n")
            w("*(Nur ausgeführt, da DGS2 bestanden hat.)*\n\n")
            w("Zeigt, ob Finanzwerte und Immobilien stärker reagieren als der Rest.\n\n")
            w("| Gruppe | n | beta | t |\n")
            w("|---|---|---|---|\n")
            for grp, d in sub_results.items():
                w(f"| {grp} | {d['n']} | {d['beta']:.4f} | {d['t']:.2f} |\n")
            w("\nEin stärkeres negatives beta bei Finanz+Immobilien stützt den Gedanken.\n")
            w("Das Ergebnis ändert nichts am Signal.\n\n")
            w("---\n\n")

        w("## Schlussfolgerung\n\n")
        passing = [r["label"] for r in [res_dgs2, res_gap] if r["bestanden"]]
        failing = [r["label"] for r in [res_dgs2, res_gap] if not r["bestanden"]]
        if passing:
            w(f"**Besteht:** {', '.join(passing)} — wird in Spur 2 eingebaut.\n\n")
        if failing:
            w(f"**Nicht bestanden:** {', '.join(failing)} — wird weggelassen.\n\n")
        if not passing:
            w("Kein Baustein besteht. Spur 2 = reine FX-Bereinigung (Baustein 1).\n\n")
        w("Dieses Ergebnis steht fest und wird nicht durch andere Laufzeiten, "
          "Zeiträume oder Messgrößen ergänzt oder korrigiert.\n\n")
        w("**Hinweis zur Reichweite:** Durchgefallen ist der Zusammenhang über "
          "vier Wochen mit dieser Messgröße in diesem Zeitraum. Das ist kein "
          "Beweis, dass US-Zinsen oder PBoC-Fixing nie auf den Abschlag wirken. "
          "Es bedeutet, dass dieser Effekt mit der gewählten Messgröße und "
          "diesem Zeitfenster nicht nachweisbar ist.\n")

    print(f"Written: {REPORT}")
    print("\n=== Done ===")
    print(f"\nFASIT: DGS2={'BESTANDEN' if res_dgs2['bestanden'] else 'NICHT BESTANDEN'}  |  "
          f"PBoC={'BESTANDEN' if res_gap['bestanden'] else 'NICHT BESTANDEN'}")


if __name__ == "__main__":
    main()
