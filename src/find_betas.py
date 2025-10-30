import pandas as pd
import numpy as np
import statsmodels.api as sm


# Load your returns
returns = pd.read_csv("./data/returns.csv", index_col=0, parse_dates=True)
kospi = returns["KOSPI_overnight_ret"]
tickers = [c for c in returns.columns if c != "KOSPI_overnight_ret"]

window = 120  # 6 months of daily data

# Precompute rolling stats for KOSPI
kospi_mean = kospi.rolling(window).mean()
kospi_var = kospi.rolling(window).var()

rolling_betas = pd.DataFrame(index=returns.index, columns=tickers)

for t in tickers:
    r = returns[t]
    r_mean = r.rolling(window).mean()
    cov = ( (r - r_mean) * (kospi - kospi_mean) ).rolling(window).mean()
    beta = cov / kospi_var
    rolling_betas[t] = beta

rolling_betas.to_csv("./data/rolling_betas_120d.csv")
print(rolling_betas.tail())
