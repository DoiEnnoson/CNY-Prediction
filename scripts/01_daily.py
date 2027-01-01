#!/usr/bin/env python3
"""
01_daily.py — Daily signal fetch and compute.

Run: python scripts/01_daily.py [--dry-run]
Triggered at 20:03 and 22:03 CST (Mon-Fri) via cron-job.org -> workflow_dispatch.
No raw prices stored. Append-only writes.
"""

import argparse
import csv
import datetime
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

import requests
import yfinance as yf
import pandas as pd

yf.set_tz_cache_location(tempfile.mkdtemp())

ROOT   = Path(__file__).parent.parent
CONFIG = ROOT / "config"
DATA   = ROOT / "data"

PAIRS_CSV  = CONFIG / "pairs_all.csv"
STARTS_CSV = CONFIG / "pair_starts.csv"
ABSCHLAEGE = DATA / "abschlaege.csv"
SIGNAL_CSV = DATA / "signal.csv"

STARTUP_DAYS  = 84
LOOKBACK_DAYS = 364
FALLBACK_DAYS = 28
MIN_FIRMS     = 10
MIN_FRACTION  = 0.80
MAX_JUMP      = 1.30

SIGNAL_COLS = [
    "date", "fetch_time", "usdcny", "usdhkd", "n_firms",
    "signal_erw", "stufe", "signal_eichler", "zieldatum", "art", "fx_quelle",
]


def load_pairs():
    pairs = []
    with open(PAIRS_CSV, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["Enddatum"]:
                continue
            h = r["H-Nummer"].zfill(5)
            a = r["A-Nummer"].zfill(6)
            pairs.append({
                "h_code":   h,
                "gruppe":   r["Gruppe"],
                "h_ticker": f"{int(h):04d}.HK",
                "a_ticker": a + (".SS" if a.startswith("6") else ".SZ"),
            })
    return pairs


def load_starts():
    m = {}
    with open(STARTS_CSV, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            m[r["h_code"]] = datetime.date.fromisoformat(r["start_date"])
    return m


def fetch_fx(retries=5, pause=12):
    """Fetch USDCNY and USDHKD via direct Yahoo v8 API with retry on 429."""
    result = {}
    for sym, key in [("USDCNY=X", "cny"), ("USDHKD=X", "hkd")]:
        url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}"
               f"?interval=1d&range=2d")
        for attempt in range(retries):
            try:
                r = requests.get(url, timeout=20,
                                 headers={"User-Agent": "Mozilla/5.0"})
                if r.status_code == 429:
                    print(f"  FX {sym}: rate-limited, waiting {pause}s")
                    time.sleep(pause)
                    continue
                r.raise_for_status()
                data = r.json()
                chart  = data["chart"]["result"][0]
                ts     = chart["timestamp"]
                closes = chart["indicators"]["quote"][0]["close"]
                for i in range(len(closes) - 1, -1, -1):
                    if closes[i] is not None:
                        result[key] = {
                            "value": closes[i],
                            "date":  datetime.date.fromtimestamp(ts[i]),
                        }
                        break
                break
            except Exception as e:
                print(f"  FX {sym} attempt {attempt + 1}: {e}")
                if attempt < retries - 1:
                    time.sleep(pause * (attempt + 1))
    return result


def fetch_stocks(pairs, chunk_size=100, retries=3):
    """
    Batch-fetch latest close+volume for all A/H tickers via yfinance.
    Returns dict: ticker -> {close, date}.
    """
    tickers = [p["h_ticker"] for p in pairs] + [p["a_ticker"] for p in pairs]
    result  = {}

    for start in range(0, len(tickers), chunk_size):
        batch = tickers[start:start + chunk_size]
        for attempt in range(retries):
            try:
                df = yf.download(batch, period="5d",
                                 auto_adjust=False, progress=False)
                if df.empty:
                    break
                multi = isinstance(df.columns, pd.MultiIndex)
                for tk in batch:
                    try:
                        c = df["Close"][tk].dropna() if multi else df["Close"].dropna()
                        v = df["Volume"][tk].dropna() if multi else df["Volume"].dropna()
                        valid = v[v > 0]
                        if valid.empty:
                            continue
                        last = valid.index[-1]
                        result[tk] = {
                            "close": float(c.loc[last]),
                            "date":  last.date(),
                        }
                    except Exception:
                        pass
                break
            except Exception as e:
                print(f"  Stocks batch {start // chunk_size + 1} attempt {attempt + 1}: {e}")
                if attempt < retries - 1:
                    time.sleep(5 * (attempt + 1))

        if start + chunk_size < len(tickers):
            time.sleep(2)

    return result


def classify(sig_pp):
    if   sig_pp >  5: return  2, "Much stronger"
    elif sig_pp >  1: return  1, "Stronger"
    elif sig_pp >= -1: return  0, "Neutral"
    elif sig_pp >= -5: return -1, "Weaker"
    else:             return -2, "Much weaker"


def load_abschlaege():
    if not ABSCHLAEGE.exists():
        return {}
    df = pd.read_csv(ABSCHLAEGE, dtype={"h_code": str})
    df["date"] = pd.to_datetime(df["date"]).dt.date
    hist = {}
    for h, g in df.groupby("h_code"):
        hist[h] = sorted(zip(g["date"].tolist(), g["D"].tolist()))
    return hist


def get_prior(hist, h_code, today):
    """D from 364 days ago (±28 days fallback)."""
    recs = hist.get(h_code, [])
    if not recs:
        return None
    target = today - datetime.timedelta(days=LOOKBACK_DAYS)
    best, best_gap = None, None
    for d, v in recs:
        gap = abs((d - target).days)
        if gap <= FALLBACK_DAYS and (best_gap is None or gap < best_gap):
            best, best_gap = v, gap
    return best


def get_last_D(hist, h_code, today):
    """Most recent D before today (for jump check)."""
    for d, v in reversed(hist.get(h_code, [])):
        if d < today:
            return v
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true",
                    help="Fetch and compute but do not write")
    args = ap.parse_args()

    today   = datetime.date.today()
    now_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%H:%M UTC")
    print(f"=== CNY-Prediction daily | {today} | dry={args.dry_run} ===")

    # Already written today?
    if not args.dry_run and SIGNAL_CSV.exists():
        df_s = pd.read_csv(SIGNAL_CSV, dtype=str)
        if str(today) in df_s["date"].values:
            print("Already written today. Exit 0.")
            return

    pairs  = load_pairs()
    starts = load_starts()
    print(f"Pairs: {len(pairs)}")

    # ── FX ─────────────────────────────────────────────────────────────────
    print("Fetching FX...")
    fx = fetch_fx()
    for key in ("cny", "hkd"):
        if key not in fx:
            print(f"ERROR: {key.upper()} fetch failed after all retries.")
            sys.exit(1)

    usdcny = fx["cny"]["value"]
    usdhkd = fx["hkd"]["value"]
    print(f"USDCNY={usdcny:.4f} ({fx['cny']['date']})  "
          f"USDHKD={usdhkd:.4f} ({fx['hkd']['date']})")

    if fx["cny"]["date"] != today or fx["hkd"]["date"] != today:
        print("FX not from today — holiday or stale. Exit green.")
        return

    # ── Stocks ─────────────────────────────────────────────────────────────
    print(f"Fetching {len(pairs) * 2} tickers...")
    prices = fetch_stocks(pairs)
    print(f"Received prices: {len(prices)}")

    hk_dates = [v["date"] for k, v in prices.items() if k.endswith(".HK")]
    cn_dates = [v["date"] for k, v in prices.items()
                if k.endswith(".SS") or k.endswith(".SZ")]

    if not hk_dates or not cn_dates:
        print("ERROR: No prices for one or both exchanges.")
        sys.exit(1)

    hk_day = Counter(hk_dates).most_common(1)[0][0]
    cn_day = Counter(cn_dates).most_common(1)[0][0]

    if hk_day != today or cn_day != today:
        print(f"Exchange last dates: HK={hk_day}, CN={cn_day}. Holiday. Exit green.")
        return

    hist = load_abschlaege()

    # Previous valid-pair count for 80% check
    prev_count = 0
    if hist:
        all_dates = [d for recs in hist.values() for d, _ in recs]
        if all_dates:
            last_d = max(all_dates)
            prev_count = sum(1 for recs in hist.values()
                             if any(d == last_d for d, _ in recs))

    # ── Discounts ──────────────────────────────────────────────────────────
    new_items  = []
    skip_jump  = []

    for p in pairs:
        h_code = p["h_code"]
        hd = prices.get(p["h_ticker"])
        ad = prices.get(p["a_ticker"])
        if hd is None or ad is None:
            continue
        if hd["date"] != today or ad["date"] != today:
            continue

        h_usd = hd["close"] / usdhkd
        a_usd = ad["close"] / usdcny
        if a_usd == 0:
            continue
        D = h_usd / a_usd - 1

        last_D = get_last_D(hist, h_code, today)
        if last_D is not None:
            ratio = (1 + D) / (1 + last_D)
            if ratio > MAX_JUMP or ratio < 1 / MAX_JUMP:
                skip_jump.append(h_code)
                print(f"  Jump-skip: {h_code}  D={D:.4f}  prev={last_D:.4f}  ratio={ratio:.3f}")
                continue

        sd = starts.get(h_code)
        if sd and (today - sd).days < STARTUP_DAYS:
            continue

        new_items.append({"date": today, "h_code": h_code, "D": round(D, 6)})

    n = len(new_items)
    print(f"Valid pairs: {n}  prev day: {prev_count}  jump-skipped: {len(skip_jump)}")

    if prev_count > 0 and n < prev_count * MIN_FRACTION:
        print(f"ERROR: 80% check failed ({n}/{prev_count} = {n / prev_count:.0%}). Exit red.")
        sys.exit(1)

    # ── Signal ─────────────────────────────────────────────────────────────
    eichler_set = {p["h_code"] for p in pairs if p["gruppe"] == "Eichler Original"}
    changes_erw = []
    changes_eo  = []

    for item in new_items:
        prior = get_prior(hist, item["h_code"], today)
        if prior is None:
            continue
        delta = (item["D"] - prior) * 100   # convert to PP
        changes_erw.append(delta)
        if item["h_code"] in eichler_set:
            changes_eo.append(delta)

    if len(changes_erw) >= MIN_FIRMS:
        sig_erw = sum(changes_erw) / len(changes_erw)
        stufe, label = classify(sig_erw)
        print(f"Signal Erw.: {sig_erw:+.3f} PP -> Stufe {stufe} ({label})  n={len(changes_erw)}")
    else:
        sig_erw, stufe = None, None
        print(f"Signal: not enough firms ({len(changes_erw)} < {MIN_FIRMS})")

    sig_eo = sum(changes_eo) / len(changes_eo) if changes_eo else None
    if sig_eo is not None:
        print(f"Signal Eichler-17: {sig_eo:+.3f} PP  n={len(changes_eo)}")

    if args.dry_run:
        print("Dry run complete. Nothing written.")
        return

    # ── Write ───────────────────────────────────────────────────────────────
    DATA.mkdir(exist_ok=True)

    new_hdr = not ABSCHLAEGE.exists()
    with open(ABSCHLAEGE, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["date", "h_code", "D"])
        if new_hdr:
            w.writeheader()
        w.writerows(new_items)

    new_hdr_s = not SIGNAL_CSV.exists()
    row = {
        "date":           str(today),
        "fetch_time":     now_utc,
        "usdcny":         round(usdcny, 4),
        "usdhkd":         round(usdhkd, 4),
        "n_firms":        len(changes_erw),
        "signal_erw":     round(sig_erw, 3) if sig_erw is not None else "",
        "stufe":          stufe if stufe is not None else "",
        "signal_eichler": round(sig_eo, 3) if sig_eo is not None else "",
        "zieldatum":      str(today + datetime.timedelta(days=LOOKBACK_DAYS)),
        "art":            "live",
        "fx_quelle":      "Yahoo",
    }
    with open(SIGNAL_CSV, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=SIGNAL_COLS)
        if new_hdr_s:
            w.writeheader()
        w.writerow(row)

    print(f"Written: {len(new_items)} abschlaege, 1 signal.")


if __name__ == "__main__":
    main()
