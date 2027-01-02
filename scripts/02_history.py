#!/usr/bin/env python3
"""
02_history.py — Historische Abschlaege und Signale berechnen.

Laeuft auf dem Mac. Eichler-Test-Rohdaten werden NUR gelesen.
Schreibt data/abschlaege.csv, data/signal.csv (art=historisch),
data/mittwoch_kontrolle.csv.

Aufruf:
  python3 scripts/02_history.py
  python3 scripts/02_history.py --eichler /path/to/Eichler-Test
  python3 scripts/02_history.py --dry-run
"""

import argparse
import csv
import datetime
import sys
import time
from collections import defaultdict
from pathlib import Path

import pandas as pd
import requests

ROOT   = Path(__file__).parent.parent
CONFIG = ROOT / "config"
DATA   = ROOT / "data"

PAIRS_CSV     = CONFIG / "pairs_all.csv"
STARTS_CSV    = CONFIG / "pair_starts.csv"
ABSCHLAEGE    = DATA / "abschlaege.csv"
SIGNAL_CSV    = DATA / "signal.csv"
MITTWOCH_CSV  = DATA / "mittwoch_kontrolle.csv"

STARTUP_DAYS  = 84
LOOKBACK_DAYS = 364
FALLBACK_DAYS = 28
MIN_FIRMS     = 10
MIN_FRACTION  = 0.80
MAX_JUMP      = 1.30

HIST_START    = datetime.date(2017, 12, 1)
SIGNAL_START  = datetime.date(2019, 1, 1)
HIST_END      = datetime.date(2026, 12, 31)
FRED_ENDS     = datetime.date(2026, 12, 24)

# Temporary corrections for days where the Yahoo supplement returned a stale rate.
# To be replaced by FRED on 2027-01-05 when full Dec 28-31 re-run is done.
CNY_CORRECTIONS = {
    datetime.date(2026, 12, 28): 6.6713,
    datetime.date(2026, 12, 29): 6.6624,
    datetime.date(2026, 12, 30): 6.6532,
}

SIGNAL_COLS = [
    "date", "fetch_time", "usdcny", "usdhkd", "n_firms",
    "signal_erw", "stufe", "signal_eichler", "zieldatum", "art", "fx_quelle",
]


def classify(sig_pp):
    if   sig_pp >  5: return  2, "Much stronger"
    elif sig_pp >  1: return  1, "Stronger"
    elif sig_pp >= -1: return  0, "Neutral"
    elif sig_pp >= -5: return -1, "Weaker"
    else:             return -2, "Much weaker"


def h_fn(h_code):
    return f"h_{int(h_code):04d}_HK.csv"


def a_fn(a_code):
    return f"a_{a_code}.csv"


def fetch_yahoo_fx_range(sym, start, end, retries=5):
    """Fetch daily FX via Yahoo v8 API for a date range."""
    p1 = int(datetime.datetime(start.year, start.month, start.day).timestamp())
    p2 = int(datetime.datetime(end.year, end.month, end.day, 23, 59).timestamp())
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}"
           f"?interval=1d&period1={p1}&period2={p2}")
    for attempt in range(retries):
        try:
            r = requests.get(url, timeout=20,
                             headers={"User-Agent": "Mozilla/5.0"})
            if r.status_code == 429:
                time.sleep(15)
                continue
            r.raise_for_status()
            data  = r.json()
            chart = data["chart"]["result"][0]
            ts    = chart["timestamp"]
            cls   = chart["indicators"]["quote"][0]["close"]
            return {
                datetime.date.fromtimestamp(t): c
                for t, c in zip(ts, cls) if c is not None
            }
        except Exception as e:
            print(f"  Yahoo FX {sym} attempt {attempt + 1}: {e}")
            time.sleep(5 * (attempt + 1))
    return {}


def build_fx_series(fred_path, yahoo_sym, hist_end, corrections=None):
    """
    Build daily FX series from FRED + Yahoo supplement for the tail.
    Only uses dates where FRED actually published a value (no forward-fill).
    Yahoo supplement adds exact dates for the post-FRED tail.
    corrections: dict {date: float} that overrides any computed value.
    Returns pd.Series indexed by pd.Timestamp.
    """
    raw  = pd.read_csv(fred_path, index_col=0, parse_dates=True)
    raw.index = pd.to_datetime(raw.index).tz_localize(None)
    rate = raw["rate"].replace(".", pd.NA).dropna().astype(float).sort_index()
    # Exact FRED dates only — no forward-fill
    series = rate.copy()

    # Yahoo supplement for missing tail (FRED_ENDS+1 .. hist_end)
    yahoo_start = FRED_ENDS + datetime.timedelta(days=1)
    if yahoo_start <= hist_end:
        print(f"  Fetching Yahoo supplement {yahoo_sym} {yahoo_start} to {hist_end}...")
        extra = fetch_yahoo_fx_range(yahoo_sym, yahoo_start, hist_end)
        for d, v in extra.items():
            series.loc[pd.Timestamp(d)] = v
        series = series.sort_index()

    # Apply corrections (override stale Yahoo values)
    if corrections:
        for d, v in corrections.items():
            series.loc[pd.Timestamp(d)] = v

    return series


def get_fx(series, dt):
    """Get FX rate for exact date dt. No forward-fill."""
    ts = pd.Timestamp(dt)
    if ts in series.index and pd.notna(series.loc[ts]):
        return float(series.loc[ts]), dt
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--eichler",
                    default=str(Path.home() / "Documents/GitHub/Eichler-Test"))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    eichler  = Path(args.eichler)
    raw_all  = eichler / "data" / "raw" / "all"
    raw_root = eichler / "data" / "raw"
    sw_path  = eichler / "data" / "processed" / "signal_wochen.csv"

    if not raw_all.exists():
        print(f"ERROR: {raw_all} not found.")
        sys.exit(1)

    print(f"=== 02_history.py | Eichler-Test: {eichler} | dry={args.dry_run} ===")

    # ── Paare ─────────────────────────────────────────────────────────────
    pairs_df = pd.read_csv(PAIRS_CSV, dtype=str)
    pairs_df = pairs_df[pairs_df["Enddatum"].fillna("") == ""].copy()
    pairs_df["h_code"] = pairs_df["H-Nummer"].str.zfill(5)
    pairs_df["a_code"] = pairs_df["A-Nummer"].str.zfill(6)
    pairs_df["start"]  = pd.to_datetime(pairs_df["Startdatum"],
                                        errors="coerce").dt.date

    starts  = dict(zip(pairs_df["h_code"], pairs_df["start"]))
    gruppen = dict(zip(pairs_df["h_code"], pairs_df["Gruppe"]))
    print(f"Active pairs: {len(pairs_df)}")

    erweitert_set = {h for h, g in gruppen.items() if g == "Erweitert"}
    eichler_set   = {h for h, g in gruppen.items() if g == "Eichler Original"}

    # ── FX ────────────────────────────────────────────────────────────────
    print("Building FX series (FRED exact dates + Yahoo tail)...")
    cny_series = build_fx_series(raw_root / "fred_cny_usd.csv",
                                 "USDCNY=X", HIST_END,
                                 corrections=CNY_CORRECTIONS)
    hkd_series = build_fx_series(raw_root / "fred_hkd_usd.csv",
                                 "USDHKD=X", HIST_END)
    print(f"CNY series: {cny_series.dropna().index.min().date()} "
          f"to {cny_series.dropna().index.max().date()}  "
          f"({len(cny_series)} points)")

    # ── Aktienkurse laden ─────────────────────────────────────────────────
    print("Loading stock prices from Eichler-Test/data/raw/all/ ...")
    stock_h = {}
    stock_a = {}

    for _, row in pairs_df.iterrows():
        h = row["h_code"]
        a = row["a_code"]
        hf = raw_all / h_fn(h)
        af = raw_all / a_fn(a)
        if not hf.exists() or not af.exists():
            continue
        dh = pd.read_csv(hf, index_col=0, parse_dates=True)
        da = pd.read_csv(af, index_col=0, parse_dates=True)
        dh.index = pd.to_datetime(dh.index).tz_localize(None)
        da.index = pd.to_datetime(da.index).tz_localize(None)
        stock_h[h] = dh.loc[dh["Volume"] > 0, "Close"]
        stock_a[a] = da.loc[da["Volume"] > 0, "Close"]

    print(f"Loaded: {len(stock_h)} H tickers, {len(stock_a)} A tickers")

    # ── Abschlaege berechnen ──────────────────────────────────────────────
    print(f"Computing discounts {HIST_START} to {HIST_END}...")
    abschlag_rows = []

    for _, row in pairs_df.iterrows():
        h  = row["h_code"]
        a  = row["a_code"]
        sd = starts.get(h)

        h_prices = stock_h.get(h)
        a_prices = stock_a.get(a)
        if h_prices is None or a_prices is None:
            continue

        both = h_prices.index.intersection(a_prices.index)
        both = both[both >= pd.Timestamp(HIST_START)]

        for ts in both:
            dt = ts.date()
            if sd and (dt - sd).days < STARTUP_DAYS:
                continue

            cny_val, _ = get_fx(cny_series, dt)
            hkd_val, _ = get_fx(hkd_series, dt)
            if cny_val is None or hkd_val is None:
                continue

            h_usd = float(h_prices.loc[ts]) / hkd_val
            a_usd = float(a_prices.loc[ts]) / cny_val
            if a_usd == 0:
                continue

            D = h_usd / a_usd - 1
            abschlag_rows.append((dt, h, round(D, 6)))

    print(f"Raw discount rows: {len(abschlag_rows)}")
    abschlag_rows.sort(key=lambda x: (x[0], x[1]))

    # 30% jump filter (chronological per pair)
    last_D   = {}
    filtered = []
    n_skip   = 0

    for dt, h, D in abschlag_rows:
        prev = last_D.get(h)
        if prev is not None:
            ratio = (1 + D) / (1 + prev)
            if ratio > MAX_JUMP or ratio < 1 / MAX_JUMP:
                n_skip += 1
                last_D[h] = D
                continue
        last_D[h] = D
        filtered.append((dt, h, D))

    print(f"After 30% jump filter: {len(filtered)} rows ({n_skip} skipped)")

    # 80% median check at abschlaege level
    _absch_date_counts: dict = {}
    for dt_c, _h, _D in filtered:
        _absch_date_counts[dt_c] = _absch_date_counts.get(dt_c, 0) + 1
    _absch_dates_sorted = sorted(_absch_date_counts)

    def _absch_median_ref(before: datetime.date) -> int:
        prior = [d for d in _absch_dates_sorted if d < before][-10:]
        if not prior:
            return 0
        cs = sorted(_absch_date_counts[d] for d in prior)
        m = len(cs) // 2
        return cs[m] if len(cs) % 2 else (cs[m - 1] + cs[m]) // 2

    skip_dates: set = set()
    for dt_c in _absch_dates_sorted:
        ref = _absch_median_ref(dt_c)
        n   = _absch_date_counts[dt_c]
        if ref > 0 and n < ref * MIN_FRACTION:
            print(f"  80% skip (abschlaege): {dt_c} ({n}/{ref} = {n/ref:.0%})")
            skip_dates.add(dt_c)

    filtered_clean = [(dt, h, D) for dt, h, D in filtered if dt not in skip_dates]
    print(f"After 80% filter: {len(filtered_clean)} rows "
          f"({len(filtered) - len(filtered_clean)} removed from {len(skip_dates)} dates)")

    # ── Live-row preservation — read before overwriting ───────────────────
    live_signal = []
    live_absch  = []
    live_dates  = set()

    if not args.dry_run:
        if SIGNAL_CSV.exists():
            with open(SIGNAL_CSV, newline="", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    if r.get("art") == "live":
                        live_signal.append(r)
                        live_dates.add(r["date"])
        if live_dates and ABSCHLAEGE.exists():
            with open(ABSCHLAEGE, newline="", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    if r["date"] in live_dates:
                        live_absch.append(r)
        print(f"Live rows to preserve: {len(live_signal)} signal, "
              f"{len(live_absch)} abschlaege")

    if not args.dry_run:
        DATA.mkdir(exist_ok=True)
        with open(ABSCHLAEGE, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["date", "h_code", "D"])
            w.writerows(filtered_clean)
        if live_absch:
            with open(ABSCHLAEGE, "a", newline="", encoding="utf-8") as f:
                w_a = csv.DictWriter(f, fieldnames=["date", "h_code", "D"])
                w_a.writerows(live_absch)
        print(f"Written: {ABSCHLAEGE} ({len(live_absch)} live rows appended)")

    # ── Signal berechnen ──────────────────────────────────────────────────
    print(f"Computing signals {SIGNAL_START} to {HIST_END}...")

    hist = defaultdict(list)
    for dt, h, D in filtered_clean:
        hist[h].append((dt, D))

    signal_dates = sorted({dt for dt, h, D in filtered_clean if dt >= SIGNAL_START})

    def get_prior(h_code, today):
        """D from 364 days ago — only PRIOR dates (never later), fallback up to 28 days back."""
        recs = hist.get(h_code, [])
        if not recs:
            return None
        target = today - datetime.timedelta(days=LOOKBACK_DAYS)
        best, best_gap = None, None
        for d, v in recs:
            if d > target:
                continue
            gap = (target - d).days
            if gap <= FALLBACK_DAYS and (best_gap is None or gap < best_gap):
                best, best_gap = v, gap
        return best

    signal_rows = []

    for dt in signal_dates:
        today_map = {h: D for d, h, D in filtered_clean if d == dt}
        if not today_map:
            continue

        cny_val, cny_src = get_fx(cny_series, dt)
        hkd_val, _       = get_fx(hkd_series, dt)
        if cny_val is None or hkd_val is None:
            continue

        fx_src = "Yahoo" if (cny_src and cny_src > FRED_ENDS) else "FRED"
        if dt in CNY_CORRECTIONS:
            fx_src = "korr"

        changes_erw = []
        changes_eo  = []

        for h, D in today_map.items():
            prior = get_prior(h, dt)
            if prior is None:
                continue
            delta = (D - prior) * 100
            if h in erweitert_set:
                changes_erw.append(delta)
            if h in eichler_set:
                changes_eo.append(delta)

        if len(changes_erw) < MIN_FIRMS:
            continue

        sig_erw = sum(changes_erw) / len(changes_erw)
        stufe, _ = classify(sig_erw)
        sig_eo  = sum(changes_eo) / len(changes_eo) if changes_eo else None

        signal_rows.append({
            "date":           str(dt),
            "fetch_time":     "00:00 UTC",
            "usdcny":         round(cny_val, 4),
            "usdhkd":         round(hkd_val, 4),
            "n_firms":        len(changes_erw),
            "signal_erw":     round(sig_erw, 3),
            "stufe":          stufe,
            "signal_eichler": round(sig_eo, 3) if sig_eo is not None else "",
            "zieldatum":      str(dt + datetime.timedelta(days=LOOKBACK_DAYS)),
            "art":            "historisch",
            "fx_quelle":      fx_src,
        })

    print(f"Signal rows: {len(signal_rows)}")

    # Spot-check Dec 23, 2026
    dec23 = next((r for r in signal_rows if r["date"] == "2026-12-23"), None)
    if dec23:
        print(f"  Dec 23 check: n_firms={dec23['n_firms']}, signal={dec23['signal_erw']} "
              f"(expect ~144 firms, ~-9.52)")

    if not args.dry_run:
        with open(SIGNAL_CSV, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=SIGNAL_COLS)
            w.writeheader()
            w.writerows(signal_rows)
        if live_signal:
            with open(SIGNAL_CSV, "a", newline="", encoding="utf-8") as f:
                w_s = csv.DictWriter(f, fieldnames=SIGNAL_COLS)
                w_s.writerows(live_signal)
            restored = {}
            with open(SIGNAL_CSV, newline="", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    if r.get("art") == "live":
                        restored[r["date"]] = r
            for orig in live_signal:
                d = orig["date"]
                if d not in restored:
                    print(f"ERROR: Live signal row {d} missing after write!")
                    sys.exit(1)
                if restored[d] != orig:
                    print(f"ERROR: Live signal row {d} changed!")
                    sys.exit(1)
            print(f"Live row integrity: OK ({len(live_signal)} rows verified)")
        if live_absch:
            restored_absch = set()
            with open(ABSCHLAEGE, newline="", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    if r["date"] in live_dates:
                        restored_absch.add((r["date"], r["h_code"], r["D"]))
            orig_absch = {(r["date"], r["h_code"], r["D"]) for r in live_absch}
            missing_absch = orig_absch - restored_absch
            if missing_absch:
                print(f"ERROR: {len(missing_absch)} live abschlaege rows missing after write!")
                sys.exit(1)
            extra_absch = restored_absch - orig_absch
            if extra_absch:
                print(f"ERROR: {len(extra_absch)} unexpected rows for live dates!")
                sys.exit(1)
            print(f"Live abschlaege integrity: OK ({len(live_absch)} rows verified)")
        print(f"Written: {SIGNAL_CSV} ({len(live_signal)} live rows appended)")

    # ── Mittwoch-Kontrolle ────────────────────────────────────────────────
    if not sw_path.exists():
        print(f"signal_wochen.csv not found at {sw_path} — skipping Wednesday check.")
        return

    print("Wednesday check (Erweitert, exact 364-day prior = also Wednesday)...")
    sw = pd.read_csv(sw_path, dtype=str)
    sw = sw[sw["gruppe"] == "Erweitert"].copy()
    sw["date"] = pd.to_datetime(sw["mittwoch"]).dt.date
    sw_map = {r["date"]: float(r["signal"]) for _, r in sw.iterrows()}

    sig_map = {
        datetime.date.fromisoformat(r["date"]): float(r["signal_erw"])
        for r in signal_rows if r["signal_erw"] != ""
    }

    kontrolle = []

    for dt, sig_tag in sig_map.items():
        if dt.weekday() != 2:   # 2 = Wednesday
            continue
        sw_raw = sw_map.get(dt)
        if sw_raw is None:
            continue

        # Exact prior Wednesday: 364 days back = guaranteed Wednesday (364 = 52*7)
        prior_dt  = dt - datetime.timedelta(days=LOOKBACK_DAYS)
        today_map = {h: D for d, h, D in filtered if d == dt}

        changes_valid = []
        n_no_prior    = 0

        for h, D_now in today_map.items():
            if h not in erweitert_set:
                continue
            recs = hist.get(h, [])
            prior_val = None
            for d2, v2 in recs:
                if d2 == prior_dt:
                    prior_val = v2
                    break
            if prior_val is None:
                n_no_prior += 1
                continue
            changes_valid.append((D_now - prior_val) * 100)

        if len(changes_valid) < MIN_FIRMS:
            continue

        sig_tag_valid = sum(changes_valid) / len(changes_valid)
        sw_pp  = sw_raw * 100
        diff   = sig_tag_valid - sw_pp

        kontrolle.append({
            "date":        str(dt),
            "n_firmen":    len(changes_valid),
            "n_no_prior":  n_no_prior,
            "signal_tag":  round(sig_tag_valid, 3),
            "signal_woche_pp": round(sw_pp, 3),
            "differenz":   round(diff, 3),
        })

    print(f"Wednesday check: {len(kontrolle)} rows")
    nonzero = [r for r in kontrolle if abs(r["differenz"]) >= 0.01]
    print(f"  Differenz >= 0.01 PP: {len(nonzero)}")
    if nonzero:
        print("  Largest deviations (top 5):")
        for r in sorted(nonzero, key=lambda x: abs(x["differenz"]), reverse=True)[:5]:
            print(f"    {r['date']}: tag={r['signal_tag']:+.3f}  "
                  f"woche={r['signal_woche_pp']:+.3f}  diff={r['differenz']:+.3f}")

    if not args.dry_run:
        with open(MITTWOCH_CSV, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=[
                "date", "n_firmen", "n_no_prior",
                "signal_tag", "signal_woche_pp", "differenz",
            ])
            w.writeheader()
            w.writerows(kontrolle)
        print(f"Written: {MITTWOCH_CSV}")

    print("=== Done ===")


if __name__ == "__main__":
    main()
