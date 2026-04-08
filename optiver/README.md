# Optiver Kaggle Competitions

Optiver has hosted multiple Kaggle competitions focused on real-world market microstructure problems. These are more ML/data-science oriented compared to IMC Prosperity's algorithmic trading focus, but the domain knowledge is highly complementary.

## Realized Volatility Prediction

**Competition:** Predict short-term realized volatility of stocks using order book and trade data.

### Code
- **`realized-volatility-prediction/taher-software/`** — LightGBM implementation with efficient feature engineering notebook

### Top Solution Writeups (Kaggle — requires Kaggle account)
- [**1st Place** — nyanp: Nearest Neighbors approach](https://www.kaggle.com/competitions/optiver-realized-volatility-prediction/discussion/274970)
- [**3rd Place** — PKSHA: "Life is Volatile"](https://www.kaggle.com/competitions/optiver-realized-volatility-prediction/discussion/274969)

### Key Concepts
- Realized volatility estimation from high-frequency data
- Feature engineering from order book snapshots
- LightGBM / gradient boosting for tabular prediction
- Nearest neighbors for volatility clustering

---

## Trading at the Close

**Competition:** Predict the closing price movements of NASDAQ stocks using auction and order book data from the last 10 minutes of trading.

### Code
- **`trading-at-the-close/liyiyan128/`** — Analysis and modeling

### Top Solution Writeups (Kaggle — requires Kaggle account)
- [**1st Place** — HYD](https://www.kaggle.com/competitions/optiver-trading-at-the-close/discussion/462890)
- [**9th Place** — Adam](https://www.kaggle.com/competitions/optiver-trading-at-the-close/discussion/462616)
- [**Blog Post** — fan2goa1's detailed writeup](https://fan2goa1.github.io/mkdocs-material/blog/2023/12/24/kaggle-optiver---trading-at-the-close)

### Key Concepts
- Closing auction mechanics
- Imbalance features (bid/ask imbalance near close)
- Time-series features in the final trading window
- Ensemble methods for robust predictions

---

## Why Study These for IMC Prep

While Prosperity is a simulated market, these Optiver competitions deal with **real market data**:
- **Volatility prediction** → directly applicable to options/derivatives products in Prosperity
- **Closing auctions** → understanding auction mechanics helps with order placement strategies
- **Feature engineering** → the same statistical techniques apply to Prosperity data analysis
- **Market microstructure** → understanding order book dynamics is core to market making
