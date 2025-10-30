import os
import re
import time
import json
import math
import requests
import pandas as pd
import yfinance as yf

CSV_PATH = "data/EWY_holdings_10272025.csv"
START = "2019-12-01"
OUTPUT_DIR = "data"
BATCH_SLEEP = 0.3   # sleep between requests to be polite

EXCH_TO_SUFFIX = {
    "Korea Exchange (Stock Market)": ".KS",  # KOSPI
    "Korea Exchange (Kosdaq)"      : ".KQ",  # KOSDAQ
}

def ensure_dirs():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

def load_holdings(csv_path: str) -> pd.DataFrame:
    df = pd.read_csv(csv_path)
    # keep equities only
    if "asset_class" in df.columns:
        df = df[df["asset_class"].astype(str).str.upper().eq("EQUITY")].copy()
    # normalize key fields
    for c in ["ticker", "name", "exchange", "as_of_date"]:
        if c in df.columns:
            df[c] = df[c].astype(str).str.strip()
    # keep only 6-digit local tickers
    is_six_digit = df["ticker"].str.fullmatch(r"\d{6}")
    dropped = df.loc[~is_six_digit, ["ticker", "exchange", "name"]]
    if not dropped.empty:
        print(f"[clean] dropping {len(dropped)} invalid tickers (not 6-digit). Example:")
        print(dropped.head(8))
    df = df[is_six_digit].copy()

    # dedupe to latest row per ticker if as_of_date present
    if "as_of_date" in df.columns:
        df["as_of_date"] = pd.to_datetime(df["as_of_date"], errors="coerce")
        df = df.sort_values(["ticker", "as_of_date"]).drop_duplicates("ticker", keep="last")
    else:
        df = df.drop_duplicates("ticker", keep="last")

    return df.reset_index(drop=True)

def map_to_yahoo_symbols(df: pd.DataFrame) -> pd.DataFrame:
    def to_yf(ticker: str, exch: str) -> str:
        suf = EXCH_TO_SUFFIX.get(exch, None)
        if suf is None:
            # fallback for unexpected exchange strings: assume KOSPI for 6-digit locals
            suf = ".KS"
        return f"{ticker}{suf}"

    df["yf_symbol"] = [to_yf(t, e) for t, e in zip(df["ticker"], df["exchange"])]
    ks_ct = (df["yf_symbol"].str.endswith(".KS")).sum()
    kq_ct = (df["yf_symbol"].str.endswith(".KQ")).sum()
    print(f"[universe] {len(df)} tickers   |   .KS: {ks_ct}   .KQ: {kq_ct}")
    return df

def build_ticker_name_map(df: pd.DataFrame) -> dict:
    # latest name per ticker (after dedupe above)
    df2 = df.dropna(subset=["ticker", "name"]).copy()
    return dict(zip(df2["ticker"].astype(str), df2["name"].astype(str)))

def fetch_one(symbol: str, start=START, max_retries=3, sleep=BATCH_SLEEP) -> pd.DataFrame | None:
    """Fetch single-symbol daily open and close prices using yfinance (no custom session)."""
    for k in range(max_retries):
        try:
            df = yf.Ticker(symbol).history(start=start, interval="1d", auto_adjust=False)
            if df is not None and not df.empty:
                # Keep only open & close
                out = df.loc[:, ["Open", "Close"]].rename(
                    columns={"Open": f"{symbol}_open", "Close": f"{symbol}_close"}
                )
                return out
        except Exception as e:
            if k == max_retries - 1:
                print(f"[fail] {symbol}: {e}")
        time.sleep(sleep)
    print(f"[miss] {symbol}: no data returned")
    return None




def fetch_panel(symbols: list[str], start=START) -> pd.DataFrame:
    out = []
    n = len(symbols)
    for i, sym in enumerate(symbols, 1):
        df_sym = fetch_one(sym, start=start)
        if df_sym is not None and not df_sym.empty:
            out.append(df_sym)
        if i % 25 == 0 or i == n:
            print(f"...downloaded {i}/{n}")
        time.sleep(BATCH_SLEEP)
    if not out:
        return pd.DataFrame()
    panel = pd.concat(out, axis=1).sort_index()
    # drop columns with all NaN
    panel = panel.loc[:, panel.notna().sum() > 0]
    return panel



def fetch_fx_series(start=START) -> pd.DataFrame:
    """Fetch USD/KRW FX and compute USD per KRW."""
    df = yf.Ticker("KRW=X").history(start=start, interval="1d", auto_adjust=False)
    if df is None or df.empty:
        raise RuntimeError("KRW=X returned no data")
    fx = df["Close"].rename("USD_KRW").to_frame()
    fx["USD_per_KRW"] = 1.0 / fx["USD_KRW"]
    return fx


def main():
    ensure_dirs()

    # 1) Load & clean holdings; map to Yahoo
    holdings = load_holdings(CSV_PATH)
    t2n = build_ticker_name_map(holdings)
    mapped = map_to_yahoo_symbols(holdings)
    symbols = sorted(mapped["yf_symbol"].unique())

    # Save universe + maps
    universe_out = mapped[["ticker", "name", "exchange", "yf_symbol"]].copy()
    universe_out.to_csv(os.path.join(OUTPUT_DIR, "universe_korea.csv"), index=False)
    with open(os.path.join(OUTPUT_DIR, "ticker_to_name.json"), "w") as f:
        json.dump(t2n, f, ensure_ascii=False, indent=2)

    # 2) Smoke test a known symbol from the list (first one)
    if not symbols:
        raise RuntimeError("No symbols built from CSV after cleaning.")
    test_sym = symbols[0]
    print(f"[smoke] testing single ticker: {test_sym}")
    test_ok = fetch_one(test_sym, start=START)
    if test_ok is None or test_ok.empty:
        print("[warn] single-ticker test returned no data. "
              "If website shows data, check network / upgrade yfinance / retry later.")

    # 3) Download panel
    prices_krw = fetch_panel(symbols, start=START)
    if prices_krw.empty:
        print("[error] No prices returned for the entire universe. "
              "If single-ticker works, try rerunning; otherwise switch to Bloomberg/FactSet.")
    else:
        print(f"[prices] shape: {prices_krw.shape}")
        # save
        prices_krw.to_parquet(os.path.join(OUTPUT_DIR, "prices_krw.parquet"))
        prices_krw.to_csv(os.path.join(OUTPUT_DIR, "prices_krw.csv.gz"), index=True, compression="gzip")

        # log missing yf symbols (requested - available)
        available = set(prices_krw.columns)
        requested = set(symbols)
        missing = sorted(requested - available)
        pd.Series(missing, name="missing_yahoo").to_csv(os.path.join(OUTPUT_DIR, "missing_yahoo_symbols.csv"), index=False)
        print(f"[prices] missing on Yahoo: {len(missing)} (logged to data/missing_yahoo_symbols.csv)")

    # 4) FX (USD/KRW and USD_per_KRW)
    fx = fetch_fx_series(start=START)
    fx.to_parquet(os.path.join(OUTPUT_DIR, "fx_usdkrw.parquet"))
    fx.to_csv(os.path.join(OUTPUT_DIR, "fx_usdkrw.csv"))
    print("[fx] saved USD_KRW and USD_per_KRW")

    print("[done] universe, prices, and FX saved in /data")

if __name__ == "__main__":
    main()
