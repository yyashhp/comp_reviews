# IMC Prosperity 1 (2023)

The original IMC Prosperity competition with ~7,000 teams. Products included pearls, bananas, coconuts, pina coladas, berries, diving gear, and more across 5 rounds.

## Solutions Included

| Folder | Place | Author | What's Inside |
|--------|-------|--------|---------------|
| `2nd-stanford-cardinal/` | **2nd** / 7007 | Shubham Anand Jain et al. | `trader.py` with complete algorithm + detailed README writeup covering all rounds |
| `57th-michalokon/` | **57th** | MichalOkon | Full simulator, per-product strategies in `strategies/`, helper modules, datasets |
| `91st-nicolassinott/` | **91st** | nicolassinott | Per-round trader scripts (`round1_trader.py` - `round5_trader.py`), Jupyter notebooks |
| `322nd-jmerle/` | **322nd** | jmerle | Clean `src/` structure, data files, author of popular community tools |

## Key Strategies by Round (from top solutions)

- **Round 1 (Pearls & Bananas):** Market-making around stable price (pearls at 10,000), linear regression for short-term prediction (bananas)
- **Round 2 (Coconuts & Pina Coladas):** Pair trading / statistical arbitrage (pina colada ≈ 15/8 × coconut)
- **Round 3 (Berries):** Pattern/seasonal trading based on time-of-day price patterns
- **Round 4 (Diving Gear & Dolphins):** Signal extraction from correlated external data (dolphin sightings → diving gear prices)
- **Round 5 (All products):** Portfolio optimization across all products

## Getting Started

```bash
# Run the 57th place solution (has its own simulator):
cd 57th-michalokon
pip install -r requirements.txt
python trader.py

# Study the 2nd place algorithm:
cd 2nd-stanford-cardinal
# Read README.md first, then study trader.py
```
