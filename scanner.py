import io, json, datetime as dt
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

def build(days):
    df = days[0][1].copy()
    old = [x for _, x in days[1:]]
    avg = pd.concat(old).groupby("SYMBOL")["TTL_TRD_QNTY"].mean() if old else pd.Series(dtype=float)
    df["vx"] = df["TTL_TRD_QNTY"] / df["SYMBOL"].map(avg)
    df["chg"] = (df["CLOSE_PRICE"] / df["PREV_CLOSE"] - 1) * 100
    df = df.dropna(subset=["chg"])
    num = lambda v: None if pd.isna(v) else round(float(v), 2)
    return [dict(s=r.SYMBOL, p=num(r.CLOSE_PRICE), c=num(r.chg), t=num(r.TURNOVER_LACS),
                 d=num(r.DELIV_PER), x=num(r.vx)) for r in df.itertuples()]

if __name__ == "__main__":
    days = fetch()
    rows = build(days)
    with open("data.json", "w") as f:
        json.dump({"date": days[0][0].isoformat(), "rows": rows}, f)
    print(days[0][0], len(rows), "stocks saved")
