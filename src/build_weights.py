import pandas as pd
from pandas.tseries.offsets import MonthEnd
import json

def build_weights_dict(
    csv_path: str,
    use_weight_col: bool = True,      # if False, recompute from market_value * fx_rate
    equity_only: bool = True,         # keep only asset_class == 'Equity'
    key_col: str = "ticker",          # could be 'isin' if you prefer stability
) -> dict:
    """
    Returns: dict like { '2019-01': {'005930.KS': 0.251, ...}, '2019-02': {...}, ... }
    """
    df = pd.read_csv(csv_path, parse_dates=["as_of_date"])

    # optional filter to equities only
    if equity_only and "asset_class" in df.columns:
        df = df[df["asset_class"].str.upper().eq("EQUITY")]

    # choose the identifier to key by (ticker or isin/sedol/cusip)
    if key_col not in df.columns:
        raise ValueError(f"{key_col} column not found in CSV")

    # anchor each row to its month (month-end)
    df["month"] = (df["as_of_date"] + MonthEnd(0)).dt.strftime("%Y-%m")

    # decide which weight to use
    if use_weight_col and "weight" in df.columns:
        # use the provided weight; will re-normalize per month
        df["w_raw"] = df["weight"].astype(float)
    else:
        # recompute from MV * FX (safer if provided 'weight' is noisy)
        if "market_value" not in df.columns:
            raise ValueError("market_value not in CSV; set use_weight_col=True or provide market_value.")
        # if market_value is NOT USD, and you have fx_rate (USD per local), convert
        if "fx_rate" in df.columns and "currency" in df.columns:
            df["mv_usd"] = df["market_value"].astype(float) * df["fx_rate"].fillna(1.0)
        else:
            # assume already USD
            df["mv_usd"] = df["market_value"].astype(float)
        df["w_raw"] = df.groupby("month")["mv_usd"].transform(lambda x: x / x.sum())

    # collapse duplicates within a month/id (sum then renormalize)
    agg = df.groupby(["month", key_col], as_index=False)["w_raw"].sum()

    # re-normalize within month to be safe
    agg["w_norm"] = agg["w_raw"] / agg.groupby("month")["w_raw"].transform("sum")

    # build nested dict: month -> {id -> weight}
    weights_dict = {}
    for m, g in agg.groupby("month"):
        weights_dict[m] = dict(zip(g[key_col], g["w_norm"]))

    return weights_dict

# Example usage:
weights_by_month = build_weights_dict("./data/EWY_holdings_10272025.csv")

with open("./data/weights.json", "w") as f:
    json.dump(weights_by_month, f, indent=4)

# weights_by_month["2023-08"]["KR1234567890"]  # lookup
