import pandas as pd
from pandas.tseries.offsets import MonthEnd

def build_ticker_name_map(csv_path: str,
                          ticker_col: str = "ticker",
                          name_col: str = "name",
                          asof_col: str = "as_of_date") -> dict:
    df = pd.read_csv(csv_path, parse_dates=[asof_col])
    # keep rows with both ticker & name
    df = df.dropna(subset=[ticker_col, name_col])
    # anchor to month for stable snapshots (optional)
    df["month"] = (df[asof_col] + MonthEnd(0))
    # pick the *latest* name seen for each ticker
    df = df.sort_values([ticker_col, asof_col])
    latest = df.groupby(ticker_col, as_index=False).tail(1)
    # build map
    ticker_to_name = dict(zip(latest[ticker_col].astype(str), latest[name_col].astype(str)))
    return ticker_to_name

# usage
# t2n = build_ticker_name_map("data/holdings_raw.csv")
