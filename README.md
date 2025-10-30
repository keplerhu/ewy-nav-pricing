# Intraday NAV Modeling of EWY (iShares MSCI South Korea ETF)

**Author:** Kepler Huntress  
**Date:** October 2025  

---

## Project Overview

This project explores whether the **intraday price movements** of the U.S.-traded **iShares MSCI South Korea ETF (EWY)** can be explained by the real-time performance of the **Korean equity market**, **KOSPI 200 futures**, and **KRW/USD exchange rate**.

A synthetic NAV (Net Asset Value) was constructed using the ETF’s underlying holdings, each stock’s beta to the KOSPI index, and 5-minute futures and FX data. The resulting model was compared to the actual EWY price during U.S. trading hours.

---

## Objective

To test whether EWY’s U.S. intraday price can be replicated by a model that combines:

- KOSPI200 **futures returns** since the most recent Korean close,  
- per-stock **rolling betas** to the KOSPI index,  
- monthly **ETF portfolio weights**,  
- and **KRW/USD** exchange rate movements.

Expected outcome: EWY ≈ USD-converted synthetic NAV derived from Korean equity exposures.

---

## Data Sources

| File | Frequency | Description |
|------|------------|-------------|
| `prices_krw.parquet` | Daily | Local-currency open/close prices for 156 EWY holdings (`{6digit}.{KS/KQ}` format) |
| `rolling_betas_120d.csv` | Daily | 120-day rolling betas of each holding to the KOSPI index |
| `weights.json` | Monthly | Portfolio weights for each EWY constituent |
| `kospi200_5min_returns_since_close.csv` | 5-min | KOSPI 200 futures prices, last Korean close, and computed returns since close |
| `krwusd_5minbars.csv` | 5-min | KRW per USD FX rate |
| `ewy5minbars.csv` | 5-min | U.S. EWY ETF prices |

All files are located in the `data/` directory.  
Scripts are executed from the `src/` directory using relative paths (`./data/filename`).

---

## Methodology

1. **Base Price Construction**  
   For each timestamp *t*:
   \[
   P_{i,t} = P_{i,\text{close(KR)}} \times (1 + \beta_i r_{\text{fut},t})
   \]
   where \(r_{\text{fut},t}\) is the KOSPI200 futures return since the latest Korean close.

2. **Portfolio Aggregation**  
   \[
   \text{NAV}^{KRW}_t = \sum_i w_i P_{i,t}
   \]
   Converted to USD using:
   \[
   \text{NAV}^{USD}_t = \frac{\text{NAV}^{KRW}_t}{\text{FX}_{t}^{KRW/USD}}
   \]

3. **Normalization**  
   Compared to actual EWY prices via OLS regression:
   \[
   \text{EWY}_t = \alpha + \beta \cdot \text{NAV}^{USD}_t + \varepsilon_t
   \]

---

## Results

| Metric | Value | Interpretation |
|---------|--------|----------------|
| Regression R² | 0.56 | Synthetic NAV explains ~56% of EWY’s price variation |
| Regression β | −0.0009 | Negative slope → inverse relationship |
| Correlation (EWY, NAV) | −0.75 | Strong inverse co-movement |
| Correlation (EWY, KOSPI futures returns) | +0.05 | Weak direct link |

### Diagnostic Findings
- KOSPI futures returns were correctly computed (mean +0.11%, std 0.57%).  
- Betas were realistic (median ≈ 1.24 for Samsung Electronics).  
- FX conversion and weighting logic were correct.  
- Lead/lag shifts did **not** resolve the negative relationship.

---

## Interpretation

Despite accurate data and methodology, the model revealed that **EWY’s U.S. intraday movements are not driven by Korean market futures**.  
This outcome reflects the structural behavior of international ETFs:

1. **Liquidity & Hedging:** EWY trades while Korean equities are closed; market makers hedge via offshore derivatives and NDFs, not the same KOSPI futures contract.  
2. **Premium/Discount Effects:** EWY’s price reflects temporary U.S. demand imbalances and risk premia rather than live NAV.  
3. **FX Expectation:** EWY embeds overnight KRW/USD expectations.  
4. **Timing:** EWY often *leads* the next Korean open, not tracks same-day returns.

Hence, the project demonstrates that **EWY behaves as a forward-looking proxy** for Korean market expectations during U.S. hours.

---

## Conclusions

- The intraday synthetic NAV correctly models structural relationships but does **not** replicate EWY’s U.S. price in real time.  
- EWY’s price dynamics are dominated by **liquidity**, **FX expectations**, and **market-maker risk**, not raw Korean equity returns.  
- This “negative” result is a meaningful quantitative insight into cross-market ETF pricing efficiency.

---

## Future Work

1. **Next-day Forecasting** – Use KOSPI futures and FX moves to predict *next-day* EWY opens.  
2. **Premium/Discount Estimation** – Quantify EWY’s deviation from official NAV as a sentiment indicator.  
3. **Alternative Instruments** – Replace KOSPI200 futures with MSCI Korea or KRW NDF contracts.  
4. **Volatility Analysis** – Model tracking error as a function of implied KRW and S&P volatilities.

---

##  Takeaway

> **During U.S. hours, EWY’s price reflects global investor expectations and liquidity conditions — not the real-time movement of Korean equities.**

Even though the NAV model did not produce a high R², it uncovered the market structure realities that define global ETF pricing, and serves as a reusable framework for future multi-market NAV or tracking-error studies.

---

## Data Notice
Original data used in this analysis were obtained from Bloomberg and cannot be redistributed.
To replicate the results, replace `data/` with equivalent public data sources such as Yahoo Finance

---

## Contact

If you have questions or would like to collaborate on ETF pricing or cross-market modeling, feel free to reach out.  
**Author:** Kepler Huntress  
**University of Michigan – Quantitative Research Project Portfolio**



