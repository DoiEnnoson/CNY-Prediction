#!/usr/bin/env python3
"""
04_spur2_b1.py — Spur 2 Baustein 1: FX-bereinigtes Signal (Historie).

Berechnet fuer jeden historischen Signaltag das FX-bereinigte Signal:
  q = USDCNY / USDHKD
  D_ber = (1 + D_heute) * q_Vergleichstag / q_heute - 1
  Änderung_ber = D_ber - D_Vergleichstag
  Signal_B1 = mean(Änderung_ber * 100) ueber Erweitert-Firmen

Output:
  data/fx_historisch.csv    FRED FX vor 2019-01-02 fuer den Live-Lauf
  data/signal_bereinigt.csv Spur-2-Ergebnisse (Baustein 1; Zinsen/PBoC noch leer)

Aufruf:
  python3 scripts/04_spur2_b1.py
  python3 scripts/04_spur2_b1.py --dry-run
  python3 scripts/04_spur2_b1.py --eichler /path/to/Eichler-Test
"""

import argparse
import bisect
import csv
import datetime
import sys
from collections import defaultdict
from pathlib import Path

import pandas as pd

ROOT    = Path(__file__).parent.parent
CONFIG  = ROOT / "config"
DATA    = ROOT / "data"

SIGNAL_CSV   = DATA / "signal.csv"
ABSCHLAEGE   = DATA / "abschlaege.csv"
FX_HIST_CSV  = DATA / "fx_historisch.csv"
SIG_BER_CSV  = DATA / "signal_bereinigt.csv"

LOOKBACK_DAYS = 364
FALLBACK_DAYS  = 28
MIN_FIRMS      = 10
PRE2019        = datetime.date(2019, 1, 1)

SIG_BER_COLS = [
    "date", "signal_spur1", "anteil_yuan",
    "anteil_zinsen", "anteil_pboc",
    "signal_bereinigt", "stufe", "zieldatum", "art",
]

# Control values from BAUAUFTRAG_Spur_2.md
CONTROL = {
    datetime.date(2026, 12, 23): (-9.520, -6.275),
    datetime.date(2026, 12, 30): (-8.155, -4.721),
    datetime.date(2020, 12, 30): (-6.513, -3.057),
}


def classify(sig_pp):
    if   sig_pp >  5: return  2
    elif sig_pp >  1: return  1
    elif sig_pp >= -1: return  0
    elif sig_pp >= -5: return -1
    else:              return -2


def load_fred_series(path):
    """Return {date: float} from FRED CSV (observation_date, rate)."""
    df = pd.read_csv(path, index_col=0, parse_dates=True)
    df.index = pd.to_datetime(df.index).tz_localize(None)
    s = df.iloc[:, 0].replace(".", pd.NA).dropna().astype(float)
    return {ts.date(): float(v) for ts, v in s.items()}


def get_prior_with_date(h_dates, h_vals, today):
    """
    Return (D_comp, comp_date) for the firm using the same fallback
    logic as 02_history.py:
      - target = today - 364 days
      - use the latest date d with d <= target and (target - d) <= 28
    Uses binary search for speed.
    """
    target = today - datetime.timedelta(days=LOOKBACK_DAYS)
    pos = bisect.bisect_right(h_dates, target) - 1
    if pos < 0:
        return None, None
    gap = (target - h_dates[pos]).days
    if gap > FALLBACK_DAYS:
        return None, None
    return h_vals[pos], h_dates[pos]


def lookup_fx(fx_dict, dt, max_back=3):
    """Look up FX for dt; fall back up to max_back days if missing."""
    for delta in range(max_back + 1):
        d = dt - datetime.timedelta(days=delta)
        v = fx_dict.get(d)
        if v is not None:
            return v, d if delta > 0 else dt
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--eichler",
                    default=str(Path.home() / "Documents/GitHub/Eichler-Test"))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    eichler  = Path(args.eichler)
    raw_root = eichler / "data" / "raw"

    print(f"=== 04_spur2_b1.py | dry={args.dry_run} ===\n")

    # ── FRED FX-Zeitreihen laden ───────────────────────────────────────────
    print("Loading FRED FX series...")
    fx_cny = load_fred_series(raw_root / "fred_cny_usd.csv")
    fx_hkd = load_fred_series(raw_root / "fred_hkd_usd.csv")
    print(f"  CNY FRED: {min(fx_cny)} to {max(fx_cny)} ({len(fx_cny)} dates)")
    print(f"  HKD FRED: {min(fx_hkd)} to {max(fx_hkd)} ({len(fx_hkd)} dates)")

    # Supplement with signal.csv for post-FRED dates
    with open(SIGNAL_CSV, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = datetime.date.fromisoformat(r["date"])
            if d not in fx_cny and r.get("usdcny"):
                fx_cny[d] = float(r["usdcny"])
            if d not in fx_hkd and r.get("usdhkd"):
                fx_hkd[d] = float(r["usdhkd"])
    print(f"  After signal.csv supplement: CNY {max(fx_cny)}, HKD {max(fx_hkd)}")

    # ── Erweitert-Gruppe ───────────────────────────────────────────────────
    pairs_df = pd.read_csv(CONFIG / "pairs_all.csv", dtype=str)
    pairs_df = pairs_df[pairs_df["Enddatum"].fillna("") == ""]
    erweitert = {r["H-Nummer"].zfill(5)
                 for _, r in pairs_df.iterrows() if r["Gruppe"] == "Erweitert"}
    print(f"\nErweitert firms (active): {len(erweitert)}")

    # ── Abschlaege laden: hist[h] = (sorted dates, vals) ──────────────────
    print("Loading abschlaege.csv...")
    raw_hist = defaultdict(list)
    with open(ABSCHLAEGE, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            d = datetime.date.fromisoformat(row["date"])
            raw_hist[row["h_code"]].append((d, float(row["D"])))
    for h in raw_hist:
        raw_hist[h].sort(key=lambda x: x[0])

    hist_dates = {h: [x[0] for x in v] for h, v in raw_hist.items()}
    hist_vals  = {h: [x[1] for x in v] for h, v in raw_hist.items()}

    total_rows = sum(len(v) for v in raw_hist.values())
    print(f"  {total_rows} rows, {len(raw_hist)} firms")

    # absch_by_date: {date: {h_code: D}} — only for Erweitert firms
    absch_by_date = defaultdict(dict)
    for h in erweitert:
        for d, D in raw_hist.get(h, []):
            absch_by_date[d][h] = D

    # ── Signal-Zeilen laden ────────────────────────────────────────────────
    print("Loading signal.csv...")
    signal_rows = []
    with open(SIGNAL_CSV, newline="", encoding="utf-8") as f:
        signal_rows = list(csv.DictReader(f))
    print(f"  {len(signal_rows)} rows")

    # ── Baustein 1 berechnen ───────────────────────────────────────────────
    print("\nComputing Baustein 1...")
    ber_rows        = []
    n_no_fx_comp    = 0
    n_too_few_firms = 0

    for sig in signal_rows:
        if sig.get("art") == "live":
            continue  # live rows: handled by daily script

        dt = datetime.date.fromisoformat(sig["date"])
        cny_today = float(sig["usdcny"])
        hkd_today = float(sig["usdhkd"])
        q_today   = cny_today / hkd_today

        today_erw = absch_by_date.get(dt, {})
        changes_ber = []

        for h in today_erw:
            d_today = today_erw[h]
            hd = hist_dates.get(h)
            hv = hist_vals.get(h)
            if hd is None:
                continue

            d_comp, comp_date = get_prior_with_date(hd, hv, dt)
            if d_comp is None:
                continue

            cny_comp, _ = lookup_fx(fx_cny, comp_date)
            hkd_comp, _ = lookup_fx(fx_hkd, comp_date)
            if cny_comp is None or hkd_comp is None:
                n_no_fx_comp += 1
                continue

            q_comp = cny_comp / hkd_comp
            d_ber  = (1 + d_today) * q_comp / q_today - 1
            changes_ber.append((d_ber - d_comp) * 100)

        if len(changes_ber) < MIN_FIRMS:
            n_too_few_firms += 1
            continue

        sig_b1     = sum(changes_ber) / len(changes_ber)
        sig_1      = float(sig["signal_erw"])
        anteil_yuan = sig_b1 - sig_1

        ber_rows.append({
            "date":             sig["date"],
            "signal_spur1":     round(sig_1, 3),
            "anteil_yuan":      round(anteil_yuan, 3),
            "anteil_zinsen":    "",
            "anteil_pboc":      "",
            "signal_bereinigt": round(sig_b1, 3),
            "stufe":            classify(sig_b1),
            "zieldatum":        sig["zieldatum"],
            "art":              sig["art"],
        })

    print(f"  Bereinigte rows written: {len(ber_rows)}")
    print(f"  Skipped (no comp FX):    {n_no_fx_comp} firm/dates")
    print(f"  Skipped (< {MIN_FIRMS} firms):   {n_too_few_firms} signal dates")

    # ── Invarianten-Check: anteil_yuan muss sich aufaddieren ──────────────
    print("\nChecking invariant: signal_spur1 + anteil_yuan == signal_bereinigt...")
    n_fail = 0
    for r in ber_rows:
        expected = float(r["signal_spur1"]) + float(r["anteil_yuan"])
        actual   = float(r["signal_bereinigt"])
        if abs(expected - actual) > 0.002:
            print(f"  FAIL {r['date']}: {expected:.3f} != {actual:.3f}")
            n_fail += 1
    if n_fail == 0:
        print("  OK — all rows consistent")
    else:
        print(f"  {n_fail} inconsistencies found")
        sys.exit(1)

    # ── Kontrollwerte prüfen ───────────────────────────────────────────────
    print("\n=== Kontrollwerte (aus BAUAUFTRAG_Spur_2.md) ===")
    ber_map  = {datetime.date.fromisoformat(r["date"]): r for r in ber_rows}
    all_ok   = True
    tol      = 0.05  # 0.05 PP Toleranz

    for ctrl_date, (exp_spur1, exp_ber) in sorted(CONTROL.items()):
        row = ber_map.get(ctrl_date)
        if row is None:
            print(f"  {ctrl_date}: NOT FOUND in output")
            all_ok = False
            continue
        got_ber = float(row["signal_bereinigt"])
        got_1   = float(row["signal_spur1"])
        ok = abs(got_ber - exp_ber) < tol and abs(got_1 - exp_spur1) < tol
        status = "OK" if ok else "FAIL"
        print(f"  {ctrl_date}: Spur1={got_1:+.3f} (exp {exp_spur1:+.3f}) | "
              f"Ber={got_ber:+.3f} (exp {exp_ber:+.3f})  [{status}]")
        if not ok:
            all_ok = False

    if not all_ok:
        print("\nERROR: Control check failed. Aborting without writing output.")
        sys.exit(1)
    print("\nAll control checks PASSED.")

    if args.dry_run:
        print("\n[dry-run] No files written.")
        return

    # ── fx_historisch.csv schreiben ────────────────────────────────────────
    dates_pre = sorted(
        d for d in set(fx_cny) & set(fx_hkd) if d < PRE2019
    )
    with open(FX_HIST_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "usdcny", "usdhkd"])
        for d in dates_pre:
            w.writerow([d, round(fx_cny[d], 4), round(fx_hkd[d], 4)])
    print(f"\nWritten: {FX_HIST_CSV} ({len(dates_pre)} rows)")

    # ── signal_bereinigt.csv schreiben ─────────────────────────────────────
    with open(SIG_BER_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=SIG_BER_COLS)
        w.writeheader()
        w.writerows(ber_rows)
    print(f"Written: {SIG_BER_CSV} ({len(ber_rows)} rows)")

    print("\n=== Done ===")


if __name__ == "__main__":
    main()
