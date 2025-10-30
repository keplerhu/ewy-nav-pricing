import pandas as pd
import yfinance as yf

pathname = './data/prices_krw.parquet'
prices_krw = pd.read_parquet(pathname)


# melt & clean
tidy = (
    prices_krw
    .stack()
    .reset_index()
    .rename(columns={"level_1": "column", 0: "price"})
)
tidy["ticker"] = tidy["column"].str.extract(r"^(\d{6})")
tidy["field"] = tidy["column"].str.extract(r"(open|close)$")
tidy = tidy.pivot_table(index=["Date", "ticker"], columns="field", values="price").reset_index()

tidy["overnight_ret"] = tidy.groupby("ticker")["open"].shift(0) / tidy.groupby("ticker")["close"].shift(1) - 1

overnight_wide = tidy.pivot(index="Date", columns="ticker", values="overnight_ret")



def get_kospi_ohlc(start, end=None):
    """
    Return a DataFrame with columns ['Open','Close'] for the KOSPI (^KS11),
    handling both single-index and MultiIndex column shapes from yfinance.
    """
    # First try the stable path: Ticker().history (usually single-index cols)
    df = yf.Ticker("^KS11").history(start=start, end=end, interval="1d", auto_adjust=False)
    if df is not None and not df.empty and {"Open","Close"}.issubset(df.columns):
        return df[["Open","Close"]].copy()

    # Fallback: yf.download (may return MultiIndex columns in different orders)
    raw = yf.download("^KS11", start=start, end=end, interval="1d", auto_adjust=False, progress=False)
    if raw is None or raw.empty:
        raise RuntimeError("yfinance returned empty data for ^KS11")

    # Case A: regular single-index columns with field names
    if not isinstance(raw.columns, pd.MultiIndex):
        if {"Open","Close"}.issubset(raw.columns):
            return raw[["Open","Close"]].copy()
        # Some builds return weird names; try to infer:
        cols_lower = {c.lower(): c for c in raw.columns}
        if "open" in cols_lower and "close" in cols_lower:
            return raw[[cols_lower["open"], cols_lower["close"]]].rename(
                columns={cols_lower["open"]:"Open", cols_lower["close"]:"Close"}
            )

    # Case B: MultiIndex columns — figure out which level holds the field names
    # Common shapes:
    #   level 0 = field, level 1 = symbol
    #   OR level 0 = symbol, level 1 = field
    lev0 = set(raw.columns.get_level_values(0))
    lev1 = set(raw.columns.get_level_values(1))

    def _from_levels(field_level):
        """Extract Open/Close when field names are in the given level (0 or 1)."""
        if field_level == 0:
            # fields at level 0, symbol(s) at level 1
            need = [("Open", "^KS11"), ("Close", "^KS11")]
            if all(t in raw.columns for t in need):
                out = pd.DataFrame({
                    "Open":  raw[("Open",  "^KS11")],
                    "Close": raw[("Close", "^KS11")],
                })
                return out
        else:
            # fields at level 1, symbol(s) at level 0
            need0 = "^KS11"
            if need0 in raw.columns.get_level_values(0):
                sub = raw.xs(need0, level=0, axis=1)
                if {"Open","Close"}.issubset(sub.columns):
                    return sub[["Open","Close"]].copy()
        return None

    # Try to detect where "Open"/"Close" live
    if {"Open","Close"} & lev0:
        out = _from_levels(0)
        if out is not None:
            return out
    if {"Open","Close"} & lev1:
        out = _from_levels(1)
        if out is not None:
            return out

    # As a last resort, flatten with both levels and search
    flat = ["{}|{}".format(a,b) for a,b in raw.columns]
    tmp = raw.copy()
    tmp.columns = flat
    cand_open  = [c for c in tmp.columns if c.lower().endswith("|open")  or c.lower().startswith("open|")]
    cand_close = [c for c in tmp.columns if c.lower().endswith("|close") or c.lower().startswith("close|")]
    if cand_open and cand_close:
        return tmp[[cand_open[0], cand_close[0]]].rename(columns={cand_open[0]:"Open", cand_close[0]:"Close"})

    raise RuntimeError(f"KOSPI frame missing Open/Close columns. Got columns: {list(raw.columns)}")

def normalize_to_date_index(df: pd.DataFrame, prefer_tz: str | None = None) -> pd.DataFrame:
    out = df.copy()
    # Ensure DatetimeIndex
    idx = pd.to_datetime(out.index)
    # Convert to given tz if tz-aware, then drop tz
    if getattr(idx, "tz", None) is not None:
        if prefer_tz:
            try: idx = idx.tz_convert(prefer_tz)
            except Exception: pass
        idx = idx.tz_localize(None)
    # Normalize to date (00:00)
    out.index = idx.normalize()
    if out.index.has_duplicates:
        out = out.groupby(level=0).last()
    return out

# 1) get KOSPI Open/Close
kospi = get_kospi_ohlc(
    start=overnight_wide.index.min(),
    end=overnight_wide.index.max()
)

# 2) compute overnight ret (open_t / close_{t-1} - 1)
kospi["overnight_ret"] = kospi["Open"] / kospi["Close"].shift(1) - 1

# 3) normalize both to DATE index
overnight_wide_d = normalize_to_date_index(overnight_wide)                # your per-ticker overnight returns (wide)
kospi_d          = normalize_to_date_index(kospi, prefer_tz="Asia/Seoul") # anchor to KRX day definition

# 4) align (date index) and combine
kospi_ret = kospi_d["overnight_ret"].rename("KOSPI_overnight_ret").reindex(overnight_wide_d.index)
aligned   = pd.concat([overnight_wide_d, kospi_ret], axis=1).dropna(subset=["KOSPI_overnight_ret"])
aligned = aligned.fillna(0)

outfile = './data/returns.csv'

aligned.to_csv(outfile)

