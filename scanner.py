import io, json, os, sys, time, math, subprocess, importlib, datetime as dt
import pandas as pd, requests

URL = "https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{:%d%m%Y}.csv"

def load(text):
    df = pd.read_csv(io.StringIO(text), skipinitialspace=True)
    df.columns = df.columns.str.strip()
    df = df[df["SERIES"].str.strip().isin(["EQ", "BE"])].copy()
    for c in ["PREV_CLOSE", "CLOSE_PRICE", "TTL_TRD_QNTY", "TURNOVER_LACS", "DELIV_PER"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df

def fetch(n=21):  # aaj (ya pichhla trading din) + uske pehle ke 20 din
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).date()
    days = []
    for i in range(50):
        d = today - dt.timedelta(days=i)
        r = requests.get(URL.format(d), headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
        if r.status_code == 200 and r.text.startswith("SYMBOL"):
            days.append((d, load(r.text)))
        if len(days) == n:
            break
    if not days:
        raise SystemExit("Bhavcopy nahi mili")
    return days

def build(days, hist=None):
    hist = hist or {}
    df = days[0][1].copy()
    old = [x for _, x in days[1:]]
    avg = pd.concat(old).groupby("SYMBOL")["TTL_TRD_QNTY"].mean() if old else pd.Series(dtype=float)
    df["vx"] = df["TTL_TRD_QNTY"] / df["SYMBOL"].map(avg)
    df["chg"] = (df["CLOSE_PRICE"] / df["PREV_CLOSE"] - 1) * 100
    for k, ser in hist.items():
        df[k] = (df["CLOSE_PRICE"] / df["SYMBOL"].map(ser) - 1) * 100
    df = df.dropna(subset=["chg"])
    num = lambda v: None if pd.isna(v) else round(float(v), 2)
    return [dict(s=r.SYMBOL, p=num(r.CLOSE_PRICE), c=num(r.chg), t=num(r.TURNOVER_LACS),
                 d=num(r.DELIV_PER), x=num(r.vx),
                 **{k: num(getattr(r, k)) for k in hist}) for r in df.itertuples()]

def close_on(target):
    for i in range(7):  # chhutti ho to pehle ka din
        d = target - dt.timedelta(days=i)
        r = requests.get(URL.format(d), headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
        if r.status_code == 200 and r.text.startswith("SYMBOL"):
            return load(r.text).drop_duplicates("SYMBOL").set_index("SYMBOL")["CLOSE_PRICE"]

def history(today):  # 3, 6, 12 mahine pehle ke closing bhav
    h = {}
    for k, n in (("r3", 91), ("r6", 182), ("r12", 365)):
        ser = close_on(today - dt.timedelta(days=n))
        if ser is not None:
            h[k] = ser
    return h

def r2(v):
    try:
        v = float(v)
        return round(v, 2) if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None

def get_yf():
    try:
        import yfinance
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "yfinance"])
        importlib.invalidate_caches()
        try:
            import yfinance
        except ImportError:
            return None
    return yfinance

def fundamentals(rows, d, old, batch=250, budget=900):
    # Roz sabse purane 250 stocks ka PE/PB/ROE/Debt-Equity taaza karta hai
    yf = get_yf()
    uni = [r["s"] for r in sorted((r for r in rows if r["p"] and r["p"] >= 20), key=lambda r: -(r["t"] or 0))[:600]]
    fund = {k: v for k, v in old.items() if k in uni}
    if yf is None:
        return fund
    start, fails, done = time.time(), 0, 0
    for s in sorted(uni, key=lambda s: fund.get(s, {}).get("u", ""))[:batch]:
        if time.time() - start > budget or fails >= 20:
            break
        try:
            i = yf.Ticker(s + ".NS").info
            roe, de = r2(i.get("returnOnEquity")), r2(i.get("debtToEquity"))
            fund[s] = {"pe": r2(i.get("trailingPE")), "pb": r2(i.get("priceToBook")),
                       "roe": None if roe is None else round(roe * 100, 2),
                       "de": None if de is None else round(de / 100, 2), "u": d.isoformat()}
            fails, done = 0, done + 1
        except Exception:
            fails += 1
        time.sleep(0.4)
    print(done, "stocks ka valuation update hua")
    return fund

if __name__ == "__main__":
    days = fetch()
    rows = build(days, history(days[0][0]))
    try:
        old = json.load(open("data.json")).get("fund", {})
    except Exception:
        old = {}
    fund = fundamentals(rows, days[0][0], old)
    with open("data.json", "w") as f:
        json.dump({"date": days[0][0].isoformat(), "rows": rows, "fund": fund}, f)
    print(days[0][0], len(rows), "stocks saved")
