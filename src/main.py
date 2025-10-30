import pandas as pd
import json
import statsmodels.api as sm

# 1) master timeline: kospi 5-min
kospi = pd.read_csv(
    "./data/kospi200_5min_returns_since_close.csv",
    parse_dates=["Date"]
).sort_values("Date")
kospi = kospi.set_index("Date")

# kospi columns expected: ['close', 'last_close', 'return_since_close']
# we will keep 'return_since_close'
# ----------------------------------------------------------------------

# 2) EWY 5-min bars
ewy = pd.read_csv(
    "./data/ewy5minbars.csv",
    parse_dates=["Date"]
).sort_values("Date").set_index("Date")

# align to master 5-min grid
ewy = ewy.reindex(kospi.index, method="ffill")
ewy.rename(columns={"Last Price": "ewy_close"}, inplace=True)

# ----------------------------------------------------------------------

# 3) KRW/USD 5-min bars
fx = pd.read_csv(
    "./data/krwusd_5minbars.csv",
    parse_dates=["Date"]
).sort_values("Date").set_index("Date")

fx = fx.reindex(kospi.index, method="ffill")
fx.rename(columns={"rate": "krw_per_usd"}, inplace=True)

# ----------------------------------------------------------------------

# 4) daily KRW equity prices (156 holdings) from parquet
# index is a datetime with date+time but we ignore time -> floor to date
prices = pd.read_parquet("./data/prices_krw.parquet")
# make sure index is datetime
if not isinstance(prices.index, pd.DatetimeIndex):
    prices.index = pd.to_datetime(prices.index)

prices["date"] = prices.index.date
# we only care about *_close columns
close_cols = [c for c in prices.columns if c.endswith("_close")]
prices_daily = (
    prices
    .groupby("date")[close_cols]
    .last()  # last row of that date -> daily close
)
prices_daily.index = pd.to_datetime(prices_daily.index)

# now we have daily close per 6-digit ticker+exchange
# ----------------------------------------------------------------------

# 5) rolling betas
betas = pd.read_csv("./data/rolling_betas_120d.csv", parse_dates=["Date"])
betas = betas.set_index("Date").sort_index()
# columns here are bare tickers, like '005930', '000660', ...

# we need betas on the 5-min grid -> reindex forward
betas_5min = betas.reindex(kospi.index.date, method="ffill")
# above gives an index of dates; we want a DatetimeIndex matching kospi
betas_5min.index = kospi.index

# ----------------------------------------------------------------------

# 6) weights by month
with open("./data/weights.json", "r") as f:
    weights_raw = json.load(f)

# turn it into a DataFrame indexed by month start
# assume keys like "2025-07" or "2025-07-01"
weights_list = []
for k, v in weights_raw.items():
    # parse key as period start
    dt = pd.to_datetime(k).to_period("M").to_timestamp()
    row = {"month": dt}
    row.update(v)
    weights_list.append(row)

weights_df = pd.DataFrame(weights_list).set_index("month").sort_index()

# now expand to 5-min by merging on month
# create month column on master timeline
nav_df = pd.DataFrame(index=kospi.index)
nav_df["month"] = nav_df.index.to_period("M").to_timestamp()

# join weights
nav_df = nav_df.join(weights_df, on="month")
# drop helper
nav_df.drop(columns=["month"], inplace=True)

# ----------------------------------------------------------------------
# 7) join kospi return, ewy, fx
nav_df = nav_df.join(kospi[["return_since_close"]])
nav_df = nav_df.join(ewy[["ewy_close"]])
nav_df = nav_df.join(fx[["krw_per_usd"]])

# ----------------------------------------------------------------------
# 8) we also need the MOST RECENT KOREAN CLOSE for each holding
# i.e. for each 5-min timestamp, look up that calendar date in prices_daily
# and take that day's close. (Korea closes once per day.)
# easiest: reindex prices_daily to 5-min by date ffill
daily_for_5min = prices_daily.reindex(kospi.index.date, method="ffill")
daily_for_5min.index = kospi.index  # same trick as with betas

# ----------------------------------------------------------------------
# 9) Now we have:
# nav_df:    weights per ticker (column names = 6-digit tickers)
# betas_5min: betas per ticker (column names = 6-digit tickers)
# daily_for_5min: close px per ticker (column names = '005930.KS_close')
#
# We must align column names.
#
# Strategy:
# - Extract base ticker from daily_for_5min columns: '005930.KS_close' -> '005930'
# - Create a version of daily_for_5min with those base names

def base_ticker(col):
    # example: '005930.KS_close'
    return col.split(".")[0] if "." in col else col.split("_")[0]

px_base_cols = {}
for c in daily_for_5min.columns:
    if c.endswith("_close"):
        t = c.split("_")[0]  # '005930.KS'
        code = t.split(".")[0]  # '005930'
        px_base_cols[c] = code

prices_by_code = daily_for_5min.rename(columns=px_base_cols)

# some columns might map to the same code (if both .KS and .KQ exist) – pick one
prices_by_code = prices_by_code.groupby(level=0, axis=1).first()

# ----------------------------------------------------------------------
# 10) Now compute the synthetic price per holding:
# price_i(t) = last_close_i(today) * (1 + futures_return(t) * beta_i(t))
# where last_close_i(today) = prices_by_code[code]
# and futures_return(t) = nav_df['return_since_close']
# we will do it vectorized

shared_index = nav_df.index

# align all three big frames
W = nav_df[[c for c in nav_df.columns if c not in ["return_since_close", "ewy_close", "krw_per_usd"]]]
B = betas_5min.reindex(shared_index)
P = prices_by_code.reindex(shared_index)

# intersect columns present in all three
common_cols = W.columns.intersection(B.columns).intersection(P.columns)

W = W[common_cols]
B = B[common_cols]
P = P[common_cols]

fut_ret = nav_df["return_since_close"].to_frame().reindex(shared_index)

# synthetic price
synthetic_px = P * (1 + fut_ret.values * B)

# ----------------------------------------------------------------------
# 11) NAV = sum_i W_i * synthetic_px_i
nav_values = (W * synthetic_px).sum(axis=1)

# build final df
final = pd.DataFrame(index=shared_index)
final["nav_calc"] = nav_values
final["ewy_close"] = nav_df["ewy_close"]
final["krw_per_usd"] = nav_df["krw_per_usd"]
final["kospi_fut_ret_since_close"] = nav_df["return_since_close"]
final['nav_calc'] = final["nav_calc"] * final["krw_per_usd"]
# (optional) keep per-holding pieces too
# for debugging:
# for c in common_cols:
#     final[f"{c}_weight"] = W[c]
#     final[f"{c}_beta"] = B[c]
#     final[f"{c}_last_close"] = P[c]

print(final.head())



# assume final df with columns nav_calc and ewy_close
X = sm.add_constant(final["nav_calc"])
y = final["ewy_close"]

model = sm.OLS(y, X, missing='drop').fit()
alpha, beta = model.params

final["nav_normalized"] = alpha + beta * final["nav_calc"]
print(model.summary())

print(final["kospi_fut_ret_since_close"].corr(final["ewy_close"].pct_change()))

