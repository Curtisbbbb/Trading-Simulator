Weekly gold trading simulator

What this does
- Simulates week-by-week trades using either (A) detailed signals (entry/TP1/TP2/TP3/SL) or (B) pre-aggregated weekly trade pip lists. The bundled dataset now includes the 4‑month (15-week) history you shared.
- Calculates pips and GBP P/L using your account calibration (0.01 lot earns/loses £0.75 for every 10 pips ≈ £0.075 per pip, so £7.50 per pip on a standard lot). Leverage 1:500 is displayed for margin context only; it doesn’t change per-pip value.
- Trades follow the 1/3 exit sequence from your playbook (first third at TP1 ≈65 pips, second third at TP2 ≈150 pips, final third at TP3 ≈340 pips with BE protection after TP1). Profits always use those realized pips even if the reported move overshoots the target.
- Randomizes each generated week by jittering the pip distances ±15%, softly shuffling order, and biasing partial participation toward catching a few more losses so the simulator feels closer to live performance.

Usage (quick)
1. Install Python 3.8+ (macOS zsh ready).
2. Run the weekly runner (example uses the built-in sample weekly profiles taken from your HTML):

```bash
python simulator/run_weekly.py --lot 0.09 --weeks 4
```

Options
- --lot: lot size to simulate (e.g. 0.09)
- --demo-lot: reference lot for the synthetic calibration trade (defaults to 0.02; override if you want the CLI to treat a different base lot as “1×” when scaling pip values)
- --pip-size: price units per pip (defaults to 0.1 for XAU: 3000 -> 3010 == 100 pips)
- --weeks: how many weeks to simulate (uses the bundled weekly profiles repeating if more weeks requested)

Files
- `simulator/sim.py`: core simulator classes and logic
- `simulator/run_weekly.py`: runner that uses the bundled weekly profiles and prints a week-by-week table
- `simulator/weekly_profiles.json`: weekly pip lists extracted from your 4‑month history (source text lives in `simulator/trader_history_raw.txt`)
- `simulator/web_weekly.html`: interactive dashboard (randomized week generator, TP hit counts, CSV export). Published via GitHub Pages through the root `index.html` redirect so you can visit https://curtisbbbb.github.io/Trading-Simulator/ directly.

Assumptions and notes
- Live calibration: per-pip GBP is fixed to £7.50 per 1.00 lot (0.01 lot ≈ £0.75 per 10 pips). Adjust `--demo-lot` if your account uses a different baseline lot size.
- Weekly pip lists in `weekly_profiles.json` are treated as the net pips per trade (already final, as the trader published). If you instead want to simulate from raw signals (entry/tps/sl), the code supports that via `simulator.Simulator.simulate_trade()`.

Next steps (optional)
- Add a CLI flag to load your own JSON signals file (detailed signals) and produce the same report.
- Export CSV/Excel of week-by-week trades and monthly aggregation.
