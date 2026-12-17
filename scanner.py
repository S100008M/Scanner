import io, json, datetime as dt
import pandas as pd, requests

URL = "https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{:%d%m%Y}.csv"

def fetch():
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).date()
    for i in range(10):  # weekend/holiday ho to pichhla trading din
        d = today - dt.timedelta(days=i)
        r = requests.get(URL.format(d), headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
        if r.status_code == 200 and r.text.startswith("SYMBOL"):
            return pd.read_csv(io.StringIO(r.text), skipinitialspace=True), d
    raise SystemExit("Pichhle 10 din ki bhavcopy nahi mili")

def build(df):
    df.columns = df.columns.str.strip()
    df = df[df["SERIES"].str.strip().isin(["EQ", "BE"])].copy()
    for c in ["PREV_CLOSE", "CLOSE_PRICE", "TTL_TRD_QNTY", "TURNOVER_LACS", "DELIV_PER"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["chg"] = (df["CLOSE_PRICE"] / df["PREV_CLOSE"] - 1) * 100
    df = df.dropna(subset=["chg"])
    return [dict(s=r.SYMBOL, p=r.CLOSE_PRICE, c=round(r.chg, 2), v=int(r.TTL_TRD_QNTY),
                 t=r.TURNOVER_LACS, d=None if pd.isna(r.DELIV_PER) else r.DELIV_PER)
            for r in df.itertuples()]

if __name__ == "__main__":
    df, d = fetch()
    rows = build(df)
    with open("data.json", "w") as f:
        json.dump({"date": d.isoformat(), "rows": rows}, f)
    print(d, len(rows), "stocks saved")
