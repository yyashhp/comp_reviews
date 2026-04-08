# General Quant Resources

Foundational quantitative finance implementations for building deeper domain knowledge.

## Option Pricing

**Folder:** `option-pricing/`

Comprehensive option pricing implementations covering:
- **European Options** — Black-Scholes, binomial trees, Monte Carlo methods
- **Exotics** — Barrier options, Asian options, lookback options, etc.
- **Implied Volatility** — Surface construction and smile modeling

### Why This Matters for IMC
IMC is one of the world's largest options market makers. Understanding option pricing theory is essential for:
- Pricing derivatives products that appear in Prosperity
- Understanding volatility and Greeks
- Building intuition for hedging strategies

---

## Micro Price

**Folder:** `micro-price/`

A complete microstructure research pipeline in numbered Jupyter notebooks:

1. **Data Collection** — Gathering order book data
2. **Data Exploration** — Understanding bid-ask dynamics
3. **Markov Estimation** — Transition matrix for order book states
4. **Micro Price** — Computing the micro price (fair value from order book)
5. **Simulations** — Simulating order book evolution
6. **Compare Micro and Simulation** — Validating the micro price model
7. **Trading in Simulation** — Testing strategies in simulated environment
8. **Execution Algorithms** — Optimal execution strategies

### Why This Matters for IMC
This is **directly relevant** to market making:
- Micro price is the foundation of fair value estimation from the order book
- Understanding bid-ask bounce and order flow is critical for market making
- Execution algorithms help minimize market impact
- The Markov chain approach to order book modeling is a common industry technique

### Getting Started
```bash
cd micro-price
pip install jupyter pandas numpy matplotlib
jupyter notebook
# Work through notebooks 1-8 in order
```
