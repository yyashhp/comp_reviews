# Trading Competition Research Library

A curated mega-repository of solutions, writeups, and research from top competitors in **IMC Prosperity** and **Optiver Kaggle** competitions, plus general quant resources. Organized for hands-on learning — clone, read, run, and learn.

> **Full credit to all original authors.** This repo aggregates their publicly shared work for educational purposes.
> Special thanks to [MarkBrezina/Ctrl-Alt-DefeatTheMarket](https://github.com/MarkBrezina/Ctrl-Alt-DefeatTheMarket) for the comprehensive guide that inspired this collection.

---

## Repository Structure

```
comp_reviews/
├── imc-prosperity-1/          # IMC Prosperity 2023 (4 solutions)
├── imc-prosperity-2/          # IMC Prosperity 2024 (8 solutions)
├── imc-prosperity-3/          # IMC Prosperity 2025 (18 solutions)
├── optiver/                   # Optiver Kaggle competitions
│   ├── realized-volatility-prediction/
│   └── trading-at-the-close/
├── general-quant/             # Option pricing & microstructure
│   ├── option-pricing/
│   └── micro-price/
└── guides/                    # Comprehensive trading guides
    └── ctrl-alt-defeat-the-market/
```

---

## IMC Prosperity 1 (2023)

| Place | Team / Author | Key Highlights | Folder |
|-------|--------------|----------------|--------|
| **2nd** / 7007 | Stanford Cardinal (Shubham Anand Jain, Konstantin Miagkov, Parth Dodhia) | Linear regression on price trends, pair trading (coconuts/pina coladas), stat arb. Detailed round-by-round writeup in README | [`imc-prosperity-1/2nd-stanford-cardinal/`](imc-prosperity-1/2nd-stanford-cardinal/) |
| **57th** | MichalOkon | Full simulator, per-product strategies, helper modules, datasets included. Well-structured codebase | [`imc-prosperity-1/57th-michalokon/`](imc-prosperity-1/57th-michalokon/) |
| **91st** | nicolassinott | Per-round trader scripts (rounds 1-5), Jupyter notebooks for analysis, manual trading scripts | [`imc-prosperity-1/91st-nicolassinott/`](imc-prosperity-1/91st-nicolassinott/) |
| **322nd** | jmerle | Clean src/ structure with data files, requirements.txt. Author of popular Prosperity visualizer/backtester tools | [`imc-prosperity-1/322nd-jmerle/`](imc-prosperity-1/322nd-jmerle/) |

**Start here:** Read the 2nd place Stanford writeup for a masterclass in round-by-round strategy evolution.

---

## IMC Prosperity 2 (2024)

| Place | Team / Author | Key Highlights | Folder |
|-------|--------------|----------------|--------|
| **2nd** / ~9000 | Linear Utility (Eric Liu, Jerry Chang, Ethan Ye) | $10K prize winners. Per-round research folders with dashboards, tutorial round included. Exceptional writeup | [`imc-prosperity-2/2nd-ericcccsliu/`](imc-prosperity-2/2nd-ericcccsliu/) |
| **9th** | jmerle (camel_case) | Solo team, 3rd Europe, 1st Netherlands. Built open-source visualizer, backtester, submitter, and leaderboard tools | [`imc-prosperity-2/9th-jmerle/`](imc-prosperity-2/9th-jmerle/) |
| **13th** | pe049395 | Per-round submissions folder | [`imc-prosperity-2/13th-pe049395/`](imc-prosperity-2/13th-pe049395/) |
| **124th** | cpartridge18 | Per-round folders with analysis, final trader script | [`imc-prosperity-2/124th-cpartridge18/`](imc-prosperity-2/124th-cpartridge18/) |
| **332nd** | edmund870 | Data analysis per round, leaderboard screenshots, detailed round folders | [`imc-prosperity-2/332nd-edmund870/`](imc-prosperity-2/332nd-edmund870/) |
| **368th** | AcreixYuan | Per-round folders including tutorial round | [`imc-prosperity-2/368th-acreixyuan/`](imc-prosperity-2/368th-acreixyuan/) |
| **381st** | David Teather | Makefile-based build, custom simulator, preprocessing pipeline, 2023 datasets for comparison | [`imc-prosperity-2/381st-davidteather/`](imc-prosperity-2/381st-davidteather/) |
| **489th** | stephen-w-choo | Per-round folders, test runner, utility modules, data modeling scripts | [`imc-prosperity-2/489th-stephen-w-choo/`](imc-prosperity-2/489th-stephen-w-choo/) |

**Start here:** The 2nd place Linear Utility writeup is one of the best Prosperity writeups ever published. Pair it with jmerle's tooling.

---

## IMC Prosperity 3 (2025)

| Place | Team / Author | Key Highlights | Folder |
|-------|--------------|----------------|--------|
| **2nd** / 12000+ | Frankfurt Hedgehogs (Timo Diehm, Arne Witt) | Polished single-file algorithm with comprehensive README writeup. Previous year prize winners | [`imc-prosperity-3/2nd-timodiehm/`](imc-prosperity-3/2nd-timodiehm/) |
| **7th** (1st USA) | CMU Physics (chrispyroberts) | Per-round folders with research, analysis notebooks, GIF visualizations | [`imc-prosperity-3/7th-chrispyroberts/`](imc-prosperity-3/7th-chrispyroberts/) |
| **9th** (2nd USA) | Alpha Animals (CarterT27) | Detailed writeup, notebooks, data files, pyproject.toml for deps | [`imc-prosperity-3/9th-cartert27/`](imc-prosperity-3/9th-cartert27/) |
| **10th** | YBansal95 | Submission files with README | [`imc-prosperity-3/10th-ybansal95/`](imc-prosperity-3/10th-ybansal95/) |
| **19th** (3rd Australia) | 5/10 Super Regs (JackRao123) | 5-member team with individual contributor folders, backtester, visualizer, deployment scripts | [`imc-prosperity-3/19th-jackrao123/`](imc-prosperity-3/19th-jackrao123/) |
| **24th** | awatatani | Per-round folders with images, clean structure | [`imc-prosperity-3/24th-awatatani/`](imc-prosperity-3/24th-awatatani/) |
| **25th** | jmerle | Prosperity3 Python package, UV-managed dependencies, detailed logs | [`imc-prosperity-3/25th-jmerle/`](imc-prosperity-3/25th-jmerle/) |
| **29th** | musashi-island | Per-round code, tools including Jupyter notebooks | [`imc-prosperity-3/29th-musashi-island/`](imc-prosperity-3/29th-musashi-island/) |
| **44th** | angus4718 | Includes detailed PDF documentation, round 5 combined algorithm | [`imc-prosperity-3/44th-angus4718/`](imc-prosperity-3/44th-angus4718/) |
| **60th** | FumeiYoruu | Includes Prosperity 1 & 2 code too, correlation analysis notebook, scripts | [`imc-prosperity-3/60th-fumeiyoruu/`](imc-prosperity-3/60th-fumeiyoruu/) |
| **89th** | ZainAlSaffi-Dev | Algo strategies, analysis folders, grid searcher for parameter optimization | [`imc-prosperity-3/89th-zainalsffi/`](imc-prosperity-3/89th-zainalsffi/) |
| **109th** | Sylvain-Topeza (alphabaguette) | Single polished round 5 algorithm file | [`imc-prosperity-3/109th-sylvain-topeza/`](imc-prosperity-3/109th-sylvain-topeza/) |
| **131st** | JamesCole809 | Autotrader + manual trading script | [`imc-prosperity-3/131st-jamescole809/`](imc-prosperity-3/131st-jamescole809/) |
| **141st** | Akezh | Per-round folders with utils module | [`imc-prosperity-3/141st-akezh/`](imc-prosperity-3/141st-akezh/) |
| **168th** | aahiill | Extensive round data, IV curve analysis logs, per-round island data | [`imc-prosperity-3/168th-aahiill/`](imc-prosperity-3/168th-aahiill/) |
| **172nd** (2nd Manual) | KengLL (Prosperity-3-Neko) | Separate algorithmic and manual folders, pyproject.toml managed. **2nd place in manual trading** | [`imc-prosperity-3/172nd-kengll-manual-2nd/`](imc-prosperity-3/172nd-kengll-manual-2nd/) |
| **238th** | milesmitchell | Bayesian optimizer notebook for parameter tuning | [`imc-prosperity-3/238th-milesmitchell/`](imc-prosperity-3/238th-milesmitchell/) |
| **287th** | JohnnyTung123 | Per-round folders | [`imc-prosperity-3/287th-johnnytung123/`](imc-prosperity-3/287th-johnnytung123/) |

**Start here:** Read the 2nd place Frankfurt Hedgehogs README, then dive into the 7th (CMU) and 9th (Alpha Animals) writeups for the most detailed round-by-round analysis.

---

## Optiver Kaggle Competitions

### Realized Volatility Prediction

| Resource | Description | Link |
|----------|-------------|------|
| **Code repo** | LightGBM with efficient feature engineering notebook | [`optiver/realized-volatility-prediction/taher-software/`](optiver/realized-volatility-prediction/taher-software/) |
| **1st place writeup** | Nearest neighbors approach by nyanp | [Kaggle Writeup](https://www.kaggle.com/competitions/optiver-realized-volatility-prediction/discussion/274970) |
| **3rd place writeup** | "Life is Volatile" by PKSHA | [Kaggle Writeup](https://www.kaggle.com/competitions/optiver-realized-volatility-prediction/discussion/274969) |

### Trading at the Close

| Resource | Description | Link |
|----------|-------------|------|
| **Code repo** | Analysis and modeling notebooks | [`optiver/trading-at-the-close/liyiyan128/`](optiver/trading-at-the-close/liyiyan128/) |
| **1st place writeup** | Solution by HYD | [Kaggle Writeup](https://www.kaggle.com/competitions/optiver-trading-at-the-close/discussion/462890) |
| **9th place writeup** | Solution by Adam | [Kaggle Writeup](https://www.kaggle.com/competitions/optiver-trading-at-the-close/discussion/462616) |
| **Blog writeup** | Detailed competition blog post | [fan2goa1 Blog](https://fan2goa1.github.io/mkdocs-material/blog/2023/12/24/kaggle-optiver---trading-at-the-close) |

---

## General Quant Resources

| Resource | Description | Folder |
|----------|-------------|--------|
| **Option Pricing** | Black-Scholes, Monte Carlo, exotic options, implied volatility surface modeling. Well-organized by option type | [`general-quant/option-pricing/`](general-quant/option-pricing/) |
| **Micro Price** | Complete microstructure research pipeline: data collection → exploration → Markov estimation → micro price → simulations → execution algorithms. Numbered notebooks for sequential learning | [`general-quant/micro-price/`](general-quant/micro-price/) |

---

## Guides

| Resource | Description | Folder |
|----------|-------------|--------|
| **Ctrl-Alt-DefeatTheMarket** | Comprehensive IMC Prosperity guide covering: getting started, glossary, alpha ideas, execution, indicators, inventory management, market basics, portfolio management, research notes, risk, trader architecture, and a full tutorial. **Start here if you're new** | [`guides/ctrl-alt-defeat-the-market/`](guides/ctrl-alt-defeat-the-market/) |

---

## Suggested Learning Path

### If you're new to algorithmic trading competitions:
1. **Read** [`guides/ctrl-alt-defeat-the-market/GETTING_STARTED.md`](guides/ctrl-alt-defeat-the-market/GETTING_STARTED.md)
2. **Study** the glossary and market basics in the guide
3. **Walk through** Prosperity 1 Stanford Cardinal writeup (simplest competition structure)
4. **Run** the 57th place Prosperity 1 simulator locally to get hands-on

### To understand IMC Prosperity deeply:
1. **Read all top-placement writeups** (2nd place in each year) — they explain the "why" behind strategies
2. **Compare solutions across placements** — see how the same product was traded differently at different skill levels
3. **Study jmerle's repos** across all 3 years — consistent top performer with excellent tooling
4. **Focus on round-by-round evolution** — most repos organize by round, making it easy to trace strategy development

### For Optiver / real-world quant prep:
1. **Work through** the micro-price notebooks sequentially (numbered 1-8)
2. **Study** option pricing implementations for derivatives knowledge
3. **Read** Kaggle competition writeups for ML-based trading approaches
4. **Apply** insights from Prosperity strategies to more realistic market scenarios

### Key strategies to extract across competitions:
- **Market making** — almost every top team implements some form of market making
- **Pair/stat arb** — trading correlated products (coconuts/pina coladas, etc.)
- **Linear regression** for short-term price prediction
- **Mean reversion** vs **momentum** — when to use which
- **Position/inventory management** — critical for risk control
- **Manual trading** game theory — often separates top teams from the rest
- **Parameter optimization** — grid search, Bayesian optimization approaches

---

## Running Code Locally

Most solutions are Python-based. To run them:

```bash
# Clone this repo
git clone https://github.com/yyashhp/comp_reviews.git
cd comp_reviews

# For repos with requirements.txt:
cd imc-prosperity-1/57th-michalokon
pip install -r requirements.txt
python trader.py

# For repos with pyproject.toml (uv-managed):
cd imc-prosperity-3/25th-jmerle
pip install uv
uv sync
# or: pip install -e .

# For Jupyter notebooks:
pip install jupyter
jupyter notebook
# Navigate to any .ipynb file
```

> **Note:** Some repos depend on the IMC Prosperity simulator/datamodel. Check each repo's README for specific setup instructions.

---

## Credits & Original Repositories

All code belongs to the original authors. This repository simply aggregates publicly available competition solutions for educational purposes.

### Prosperity 1 (2023)
- [ShubhamAnandJain/IMC-Prosperity-2023-Stanford-Cardinal](https://github.com/ShubhamAnandJain/IMC-Prosperity-2023-Stanford-Cardinal) — 2nd place
- [MichalOkon/imc_prosperity](https://github.com/MichalOkon/imc_prosperity) — 57th place
- [nicolassinott/IMC_Prosperity](https://github.com/nicolassinott/IMC_Prosperity) — 91st place
- [jmerle/imc-prosperity](https://github.com/jmerle/imc-prosperity) — 322nd place

### Prosperity 2 (2024)
- [ericcccsliu/imc-prosperity-2](https://github.com/ericcccsliu/imc-prosperity-2) — 2nd place
- [jmerle/imc-prosperity-2](https://github.com/jmerle/imc-prosperity-2) — 9th place
- [pe049395/IMC-Prosperity-2024](https://github.com/pe049395/IMC-Prosperity-2024) — 13th place
- [cpartridge18/prosperity-24](https://github.com/cpartridge18/prosperity-24) — 124th place
- [edmund870/2024-IMC-Global-Trading-Challenge](https://github.com/edmund870/2024-IMC-Global-Trading-Challenge) — 332nd place
- [AcreixYuan/IMC-Prosperity-2](https://github.com/AcreixYuan/IMC-Prosperity-2) — 368th place
- [davidteather/imc-prosperity-2024](https://github.com/davidteather/imc-prosperity-2024) — 381st place
- [stephen-w-choo/imc-prosperity-2024](https://github.com/stephen-w-choo/imc-prosperity-2024) — 489th place

### Prosperity 3 (2025)
- [TimoDiehm/imc-prosperity-3](https://github.com/TimoDiehm/imc-prosperity-3) — 2nd place
- [chrispyroberts/imc-prosperity-3](https://github.com/chrispyroberts/imc-prosperity-3) — 7th place
- [CarterT27/imc-prosperity-3](https://github.com/CarterT27/imc-prosperity-3) — 9th place
- [YBansal95/imc-prosperity-3](https://github.com/YBansal95/imc-prosperity-3) — 10th place
- [JackRao123/prosperity-crushers](https://github.com/JackRao123/prosperity-crushers) — 19th place
- [awatatani/imc-prosperity3-trading](https://github.com/awatatani/imc-prosperity3-trading) — 24th place
- [jmerle/imc-prosperity-3](https://github.com/jmerle/imc-prosperity-3) — 25th place
- [musashi-island/prosperity3](https://github.com/musashi-island/prosperity3) — 29th place
- [angus4718/imc-prosperity-3-public](https://github.com/angus4718/imc-prosperity-3-public) — 44th place
- [FumeiYoruu/imc-prosperity-3](https://github.com/FumeiYoruu/imc-prosperity-3) — 60th place
- [ZainAlSaffi-Dev/imc-prosperity3](https://github.com/ZainAlSaffi-Dev/imc-prosperity3) — 89th place
- [Sylvain-Topeza/imc-prosperity-3](https://github.com/Sylvain-Topeza/imc-prosperity-3) — 109th place
- [JamesCole809/IMC-Prosperity-3](https://github.com/JamesCole809/IMC-Prosperity-3) — 131st place
- [Akezh/imc_trading_2025](https://github.com/Akezh/imc_trading_2025) — 141st place
- [aahiill/IMC-Prosperity-3](https://github.com/aahiill/IMC-Prosperity-3) — 168th place
- [KengLL/Prosperity-3-Neko](https://github.com/KengLL/Prosperity-3-Neko) — 172nd place (2nd in manual)
- [milesmitchell/imc_prosperity_3](https://github.com/milesmitchell/imc_prosperity_3) — 238th place
- [JohnnyTung123/imc-prosperity-3](https://github.com/JohnnyTung123/imc-prosperity-3) — 287th place

### Optiver
- [taher-software/Optiver-Realized-Volatility-Prediction](https://github.com/taher-software/Optiver-Realized-Volatility-Prediction)
- [liyiyan128/optiver-trading-at-the-close](https://github.com/liyiyan128/optiver-trading-at-the-close)

### General Quant
- [Robin-Guilliou/Option-Pricing](https://github.com/Robin-Guilliou/Option-Pricing)
- [xhshenxin/Micro_Price](https://github.com/xhshenxin/Micro_Price)

### Guides
- [MarkBrezina/Ctrl-Alt-DefeatTheMarket](https://github.com/MarkBrezina/Ctrl-Alt-DefeatTheMarket)
