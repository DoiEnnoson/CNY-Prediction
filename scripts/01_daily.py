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

PAIRS_CSV    = CONFIG / "pairs_all.csv"
STARTS_CSV   = CONFIG / "pair_starts.csv"
ABSCHLAEGE   = DATA / "abschlaege.csv"
SIGNAL_CSV   = DATA / "signal.csv"
SIG_BER_CSV  = DATA / "signal_bereinigt.csv"
FX_HIST_CSV  = DATA / "fx_historisch.csv"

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

SIG_BER_COLS = [
    "date", "signal_spur1", "anteil_yuan",
    "signal_bereinigt", "stufe", "zieldatum", "art",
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
    """Fetch USDCNY, USDHKD and USDCNH via Yahoo v8 API with retry."""
    result = {}
    for sym, key in [("USDCNY=X", "cny"), ("USDHKD=X", "hkd"), ("USDCNH=X", "cnh")]:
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
    Batch-fetch latest close+volume for all A/H tickers.
    Retries missing tickers individually after the main sweep.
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

    # Retry missing tickers individually
    missing = [t for t in tickers if t not in result]
    if missing:
        print(f"  Retrying {len(missing)} missing tickers individually...")
        for tk in missing:
            for attempt in range(2):
                try:
                    df = yf.download([tk], period="5d",
                                     auto_adjust=False, progress=False)
                    if df.empty:
                        break
                    multi = isinstance(df.columns, pd.MultiIndex)
                    c = df["Close"][tk].dropna() if multi else df["Close"].dropna()
                    v = df["Volume"][tk].dropna() if multi else df["Volume"].dropna()
                    valid = v[v > 0]
                    if valid.empty:
                        break
                    last = valid.index[-1]
                    result[tk] = {"close": float(c.loc[last]), "date": last.date()}
                    break
                except Exception:
                    if attempt < 1:
                        time.sleep(3)

    return result


def fetch_fx_for_date(target_date, retries=5, pause=12):
    """Fetch USDCNY and USDHKD for a specific recent date (up to ~30 days back).
    CNH is set equal to CNY so real-time spread checks become no-ops in test mode."""
    result = {}
    for sym, key in [("USDCNY=X", "cny"), ("USDHKD=X", "hkd")]:
        url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}"
               f"?interval=1d&range=30d")
        for attempt in range(retries):
            try:
                r = requests.get(url, timeout=20,
                                 headers={"User-Agent": "Mozilla/5.0"})
                if r.status_code == 429:
                    print(f"  FX {sym}: rate-limited, waiting {pause}s")
                    time.sleep(pause)
                    continue
                r.raise_for_status()
                data   = r.json()
                chart  = data["chart"]["result"][0]
                ts     = chart["timestamp"]
                closes = chart["indicators"]["quote"][0]["close"]
                for i in range(len(ts) - 1, -1, -1):
                    if closes[i] is not None:
                        d = datetime.date.fromtimestamp(ts[i])
                        if d == target_date:
                            result[key] = {"value": closes[i], "date": d}
                            break
                break
            except Exception as e:
                print(f"  FX {sym} attempt {attempt + 1}: {e}")
                if attempt < retries - 1:
                    time.sleep(pause * (attempt + 1))
    if "cny" in result:
        result["cnh"] = {"value": result["cny"]["value"], "date": result["cny"]["date"]}
    return result


def fetch_stocks_for_date(pairs, target_date, chunk_size=100, retries=3):
    """Fetch stock closes for a specific historical date via yfinance date range."""
    tickers   = [p["h_ticker"] for p in pairs] + [p["a_ticker"] for p in pairs]
    result    = {}
    start_str = str(target_date - datetime.timedelta(days=1))
    end_str   = str(target_date + datetime.timedelta(days=1))

    for start in range(0, len(tickers), chunk_size):
        batch = tickers[start:start + chunk_size]
        for attempt in range(retries):
            try:
                df = yf.download(batch, start=start_str, end=end_str,
                                 auto_adjust=False, progress=False)
                if df.empty:
                    break
                multi = isinstance(df.columns, pd.MultiIndex)
                for tk in batch:
                    try:
                        c = df["Close"][tk] if multi else df["Close"]
                        v = df["Volume"][tk] if multi else df["Volume"]
                        c_day = c[[ts.date() == target_date
                                   for ts in c.index]].dropna()
                        v_day = v[[ts.date() == target_date
                                   for ts in v.index]].dropna()
                        if c_day.empty or v_day.empty:
                            continue
                        if float(v_day.iloc[0]) <= 0:
                            continue
                        result[tk] = {"close": float(c_day.iloc[0]),
                                      "date":  target_date}
                    except Exception:
                        pass
                break
            except Exception as e:
                print(f"  Stocks batch {start // chunk_size + 1} attempt {attempt + 1}: {e}")
                if attempt < retries - 1:
                    time.sleep(5 * (attempt + 1))

        if start + chunk_size < len(tickers):
            time.sleep(2)

    missing = [t for t in tickers if t not in result]
    if missing:
        print(f"  Retrying {len(missing)} missing tickers individually...")
        for tk in missing:
            for attempt in range(2):
                try:
                    df = yf.download([tk], start=start_str, end=end_str,
                                     auto_adjust=False, progress=False)
                    if df.empty:
                        break
                    multi = isinstance(df.columns, pd.MultiIndex)
                    c = df["Close"][tk] if multi else df["Close"]
                    v = df["Volume"][tk] if multi else df["Volume"]
                    c_day = c[[ts.date() == target_date for ts in c.index]].dropna()
                    v_day = v[[ts.date() == target_date for ts in v.index]].dropna()
                    if c_day.empty or v_day.empty or float(v_day.iloc[0]) <= 0:
                        break
                    result[tk] = {"close": float(c_day.iloc[0]), "date": target_date}
                    break
                except Exception:
                    if attempt < 1:
                        time.sleep(3)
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
    """D from 364 days ago — only PRIOR dates (never later), fallback up to 28 days back."""
    recs = hist.get(h_code, [])
    if not recs:
        return None
    target = today - datetime.timedelta(days=LOOKBACK_DAYS)
    best, best_gap = None, None
    for d, v in recs:
        if d > target:
            continue                       # never use a later date
        gap = (target - d).days
        if gap <= FALLBACK_DAYS and (best_gap is None or gap < best_gap):
            best, best_gap = v, gap
    return best


def get_last_D(hist, h_code, today):
    """Most recent D before today (for jump check)."""
    for d, v in reversed(hist.get(h_code, [])):
        if d < today:
            return v
    return None


def get_prior_with_date(hist, h_code, today):
    """Like get_prior but also returns the comparison date."""
    recs = hist.get(h_code, [])
    if not recs:
        return None, None
    target   = today - datetime.timedelta(days=LOOKBACK_DAYS)
    best_val, best_date, best_gap = None, None, None
    for d, v in recs:
        if d > target:
            continue
        gap = (target - d).days
        if gap <= FALLBACK_DAYS and (best_gap is None or gap < best_gap):
            best_val, best_date, best_gap = v, d, gap
    return best_val, best_date


def load_fx_all():
    """Build {date: (cny, hkd)} from signal.csv and fx_historisch.csv."""
    fx = {}
    if FX_HIST_CSV.exists():
        with open(FX_HIST_CSV, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                d = datetime.date.fromisoformat(r["date"])
                fx[d] = (float(r["usdcny"]), float(r["usdhkd"]))
    if SIGNAL_CSV.exists():
        with open(SIGNAL_CSV, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                d = datetime.date.fromisoformat(r["date"])
                if r.get("usdcny") and r.get("usdhkd"):
                    fx[d] = (float(r["usdcny"]), float(r["usdhkd"]))
    return fx


def classify_ber(sig_pp):
    if   sig_pp >  5: return  2
    elif sig_pp >  1: return  1
    elif sig_pp >= -1: return  0
    elif sig_pp >= -5: return -1
    else:              return -2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true",
                    help="Fetch and compute but do not write")
    ap.add_argument("--test-date",
                    help="Override today for integration testing (YYYY-MM-DD)")
    args = ap.parse_args()

    test_mode = bool(args.test_date)
    today = (datetime.date.fromisoformat(args.test_date) if test_mode
             else datetime.date.today())
    now_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%H:%M UTC")
    print(f"=== CNY-Prediction daily | {today} | "
          f"dry={args.dry_run} | test={test_mode} ===")

    # Already written today? + extract last stored CNY for stale check
    last_stored_cny = None
    if SIGNAL_CSV.exists():
        df_s = pd.read_csv(SIGNAL_CSV, dtype=str)
        if not args.dry_run and str(today) in df_s["date"].values:
            print("Already written today. Exit 0.")
            return
        vals = df_s["usdcny"].replace("", pd.NA).dropna()
        if not vals.empty:
            last_stored_cny = float(vals.iloc[-1])

    pairs  = load_pairs()
    starts = load_starts()
    print(f"Pairs: {len(pairs)}")

    erweitert_set = {p["h_code"] for p in pairs if p["gruppe"] == "Erweitert"}
    eichler_set   = {p["h_code"] for p in pairs if p["gruppe"] == "Eichler Original"}

    # ── FX (fetch now; holiday check deferred to stock exchange check) ──────
    if test_mode:
        print(f"[TEST] Fetching historical FX for {today}...")
        fx = fetch_fx_for_date(today)
    else:
        print("Fetching FX...")
        fx = fetch_fx()
    for key in ("cny", "hkd", "cnh"):
        if key not in fx:
            print(f"ERROR: {key.upper()} fetch failed after all retries.")
            sys.exit(1)

    usdcny = fx["cny"]["value"]
    usdhkd = fx["hkd"]["value"]
    usdcnh = fx["cnh"]["value"]
    print(f"USDCNY={usdcny:.4f} ({fx['cny']['date']})  "
          f"USDHKD={usdhkd:.4f}  USDCNH={usdcnh:.4f} ({fx['cnh']['date']})")

    # ── Stocks ─────────────────────────────────────────────────────────────
    if test_mode:
        print(f"[TEST] Fetching historical stocks for {today}...")
        prices = fetch_stocks_for_date(pairs, today)
    else:
        print(f"Fetching {len(pairs) * 2} tickers...")
        prices = fetch_stocks(pairs)
    print(f"Received prices: {len(prices)}")

    hk_dates = [v["date"] for k, v in prices.items() if k.endswith(".HK")]
    cn_dates  = [v["date"] for k, v in prices.items()
                 if k.endswith(".SS") or k.endswith(".SZ")]

    if not hk_dates or not cn_dates:
        print("ERROR: No prices for one or both exchanges.")
        sys.exit(1)

    hk_day = Counter(hk_dates).most_common(1)[0][0]
    cn_day = Counter(cn_dates).most_common(1)[0][0]

    # Holiday = stocks decide (not FX)
    if hk_day != today or cn_day != today:
        print(f"Exchange last dates: HK={hk_day}, CN={cn_day}. Holiday. Exit green.")
        return

    # FX staleness — only flagged AFTER confirming stocks traded
    if fx["cny"]["date"] != today or fx["hkd"]["date"] != today:
        print(f"ERROR: Stocks traded but FX is stale "
              f"(CNY: {fx['cny']['date']}, HKD: {fx['hkd']['date']}). Exit red.")
        sys.exit(1)

    # CNH deviation: >0.5% spread signals onshore rate suspect
    if abs(usdcny / usdcnh - 1) > 0.005:
        print(f"ERROR: CNY/CNH spread > 0.5% "
              f"(CNY={usdcny:.4f}, CNH={usdcnh:.4f}). Exit red.")
        sys.exit(1)

    # Stale CNY: unchanged 4-decimal value AND >0.2% spread from CNH
    if (last_stored_cny is not None
            and round(usdcny, 4) == round(last_stored_cny, 4)
            and abs(usdcny / usdcnh - 1) > 0.002):
        print(f"ERROR: USDCNY={usdcny:.4f} unchanged from last stored value "
              f"AND >0.2% from CNH ({usdcnh:.4f}). Stale rate. Exit red.")
        sys.exit(1)

    hist = load_abschlaege()

    # Median pair count over last 10 stored trading days for 80% check
    prev_count = 0
    if hist:
        all_dates_sorted = sorted({d for recs in hist.values() for d, _ in recs},
                                  reverse=True)
        last_10 = all_dates_sorted[:10]
        if last_10:
            counts = sorted(
                sum(1 for recs in hist.values() if any(d2 == day for d2, _ in recs))
                for day in last_10
            )
            mid = len(counts) // 2
            prev_count = (counts[mid] if len(counts) % 2
                          else (counts[mid - 1] + counts[mid]) // 2)

    # ── Discounts ──────────────────────────────────────────────────────────
    new_items = []
    skip_jump = []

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
    print(f"Valid pairs: {n}  median-10: {prev_count}  jump-skipped: {len(skip_jump)}")

    if prev_count > 0 and n < prev_count * MIN_FRACTION:
        print(f"ERROR: 80% check failed ({n}/{prev_count} = {n / prev_count:.0%}). Exit red.")
        sys.exit(1)

    # ── Signal ─────────────────────────────────────────────────────────────
    changes_erw = []
    changes_eo  = []

    for item in new_items:
        prior = get_prior(hist, item["h_code"], today)
        if prior is None:
            continue
        delta = (item["D"] - prior) * 100
        if item["h_code"] in erweitert_set:
            changes_erw.append(delta)
        if item["h_code"] in eichler_set:
            changes_eo.append(delta)

    if len(changes_erw) >= MIN_FIRMS:
        sig_erw = sum(changes_erw) / len(changes_erw)
        stufe, label = classify(sig_erw)
        print(f"Signal Erweitert: {sig_erw:+.3f} PP -> Stufe {stufe} ({label})  n={len(changes_erw)}")
    else:
        print(f"ERROR: not enough Erweitert firms ({len(changes_erw)} < {MIN_FIRMS}). Exit red.")
        sys.exit(1)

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
        "art":            "test" if test_mode else "live",
        "fx_quelle":      "Yahoo",
    }
    with open(SIGNAL_CSV, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=SIGNAL_COLS)
        if new_hdr_s:
            w.writeheader()
        w.writerow(row)

    print(f"Written: {len(new_items)} abschlaege, 1 signal.")

    # ── Spur 2: FX-bereinigtes Signal (Baustein 1) ─────────────────────────
    # Fehler in Spur 2 duerfen Spur 1 nie aufhalten.
    try:
        if sig_erw is not None:
            fx_all  = load_fx_all()
            q_today = usdcny / usdhkd
            changes_ber = []

            for item in new_items:
                if item["h_code"] not in erweitert_set:
                    continue
                d_today = item["D"]
                d_comp, comp_date = get_prior_with_date(hist, item["h_code"], today)
                if d_comp is None or comp_date is None:
                    continue
                cny_comp = hkd_comp = None
                for back in range(4):
                    fxd = comp_date - datetime.timedelta(days=back)
                    if fxd in fx_all:
                        cny_comp, hkd_comp = fx_all[fxd]
                        break
                if cny_comp is None or hkd_comp is None:
                    continue
                q_comp = cny_comp / hkd_comp
                d_ber  = (1 + d_today) * q_comp / q_today - 1
                changes_ber.append((d_ber - d_comp) * 100)

            if len(changes_ber) >= MIN_FIRMS:
                sig_b1      = sum(changes_ber) / len(changes_ber)
                anteil_yuan = sig_b1 - sig_erw
                ber_row = {
                    "date":             str(today),
                    "signal_spur1":     round(sig_erw, 3),
                    "anteil_yuan":      round(anteil_yuan, 3),
                    "signal_bereinigt": round(sig_b1, 3),
                    "stufe":            classify_ber(sig_b1),
                    "zieldatum":        str(today + datetime.timedelta(days=LOOKBACK_DAYS)),
                    "art":              "test" if test_mode else "live",
                }
                new_ber_hdr = not SIG_BER_CSV.exists()
                with open(SIG_BER_CSV, "a", newline="", encoding="utf-8") as f:
                    w = csv.DictWriter(f, fieldnames=SIG_BER_COLS)
                    if new_ber_hdr:
                        w.writeheader()
                    w.writerow(ber_row)
                print(f"Spur 2 written: signal_bereinigt={sig_b1:+.3f}  "
                      f"anteil_yuan={anteil_yuan:+.3f}  n={len(changes_ber)}")
            else:
                print(f"Spur 2: not enough Erweitert firms "
                      f"({len(changes_ber)} < {MIN_FIRMS}). Skipped.")
        else:
            print("Spur 2: skipped (sig_erw is None).")
    except Exception as exc:
        print(f"Spur 2 ERROR (Spur 1 unaffected): {exc}")


if __name__ == "__main__":
    main()
