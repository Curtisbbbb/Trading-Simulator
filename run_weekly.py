#!/usr/bin/env python3
"""Run a weekly simulation using the bundled weekly_profiles.json and the Simulator.

This script inserts the project root into sys.path so it can be executed directly (e.g.
`python3 simulator/run_weekly.py`) without module import errors.
"""
import json
import argparse
import random
import sys
from pathlib import Path

# Make sure project root (parent of this `simulator` folder) is on sys.path so
# `from simulator.sim import Simulator` works when executing this file directly.
project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from simulator.sim import Simulator

PIP_VALUE_PER_LOT_GBP = 7.5  # 0.01 lot earns/loses £0.75 per 10 pips (≈£0.075 per pip)


def load_weekly_profiles(path: Path):
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    return data.get("weekly_profiles", [])


def profile_sequence(profile):
    """Return the ordered pip list for a profile, supporting both new (sequence) and legacy (wins/loses) formats."""
    if "sequence" in profile:
        return list(profile["sequence"])
    wins = list(profile.get("wins", []))
    losses = [-abs(v) for v in profile.get("loses", [])]
    return wins + losses


def clamp(value, low, high):
    return max(low, min(high, value))


def snap_pip(value):
    if not value:
        return 20.0
    sign = 1 if value >= 0 else -1
    magnitude = max(20.0, abs(value))
    magnitude = round(magnitude / 10.0) * 10.0
    return sign * magnitude


def jitter_pip_value(value, low=0.85, high=1.25):
    sign = 1 if value >= 0 else -1
    magnitude = max(20.0, abs(value))
    noise = random.uniform(low, high)
    adjusted = round((magnitude * noise) / 10.0) * 10.0
    adjusted = max(20.0, adjusted)
    return sign * adjusted


def soft_shuffle(seq):
    arr = list(seq)
    for i in range(len(arr) - 1):
        if random.random() < 0.25:
            swap_offset = random.randint(1, min(3, len(arr) - i - 1))
            j = i + swap_offset
            arr[i], arr[j] = arr[j], arr[i]
    return arr


def inject_extra_losses(arr, sl_size=65.0):
    count = 2 if random.random() < 0.6 else 1
    for _ in range(count):
        loss_mag = snap_pip(random.uniform(sl_size * 0.9, sl_size * 1.7))
        value = -abs(loss_mag)
        pos = random.randint(0, len(arr))
        arr.insert(pos, value)
    return arr


def scale_net(arr, net_min=2300.0, net_max=4200.0, pick_min=2600.0, pick_max=3800.0):
    target = random.uniform(pick_min, pick_max)
    target = clamp(target, net_min, net_max)
    current = sum(arr)
    if abs(current) < 1:
        current = 1
    factor = target / current
    scaled = [snap_pip(v * factor) for v in arr]
    new_net = sum(scaled)
    if new_net > net_max:
        ratio = net_max / new_net
        scaled = [snap_pip(v * ratio) for v in scaled]
    return scaled


def randomized_sequence(profile):
    base = profile_sequence(profile)
    mutated = [jitter_pip_value(v) for v in base]
    mutated = soft_shuffle(mutated)
    mutated = inject_extra_losses(mutated)
    mutated = scale_net(mutated)
    return soft_shuffle(mutated)


def pretty_print_week(week_idx, week_res, balance):
    realized = week_res.get('total_realized_pips', week_res['total_pips'])
    print(
        f"Week {week_idx+1}: trades={len(week_res['rows'])} reported_pips={week_res['total_pips']:.1f} realized_pips={realized:.1f} total_profit={week_res['total_profit']:.2f} balance={balance:.2f}"
    )
    for r in week_res['rows']:
        sign = '✅' if r['pips'] >= 0 else '❌'
        hit = r.get('hit', '')
        realized = r.get('realized_pips', r['pips'])
        hit_txt = f" ({hit})" if hit else ''
        print(f"  {sign} pips={r['pips']:+.1f}{hit_txt} realized={realized:+.1f} profit={r['profit']:+.2f}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--lot', type=float, required=True, help='lot size to simulate, e.g. 0.09')
    parser.add_argument('--demo-lot', type=float, default=0.02, help='lot used in your demo trade (default 0.02)')
    parser.add_argument('--pip-size', type=float, default=0.1, help='price units per pip (XAU default 0.1)')
    parser.add_argument('--weeks', type=int, default=4, help='how many weeks to simulate')
    args = parser.parse_args()

    base = Path(__file__).parent
    profiles = load_weekly_profiles(base / 'weekly_profiles.json')

    pip_value_per_lot = PIP_VALUE_PER_LOT_GBP
    demo_trade = {
        'entry': 0.0,
        'exit': args.pip_size,
        'loss_amount': -pip_value_per_lot * args.demo_lot,
        'lot': args.demo_lot
    }

    sim = Simulator(pip_size=args.pip_size, demo_trade=demo_trade, demo_lot=args.demo_lot)

    # start with zero or optionally start balance in the README/HTML; we'll start at 0 and show cumulative
    balance = 0.0

    print(f"Simulating {args.weeks} weeks with lot={args.lot}, pip_size={args.pip_size}, demo_lot={args.demo_lot}")
    print(f"Per-pip (1.00 lot) fixed at £{pip_value_per_lot:.4f} (0.01 lot ≈ £0.75 per 10 pips)")
    weeks = []
    for i in range(args.weeks):
        profile = profiles[i % len(profiles)]
        week_res = sim.simulate_weekly_pips(randomized_sequence(profile), args.lot)
        balance += week_res['total_profit']
        pretty_print_week(i, week_res, balance)
        weeks.append(week_res)

    print('\nSummary:')
    total_pips = 0.0
    total_realized = 0.0
    total_profit = 0.0
    for week_res in weeks:
        total_pips += week_res['total_pips']
        total_realized += week_res.get('total_realized_pips', week_res['total_pips'])
        total_profit += week_res['total_profit']

    print(f"Total pips over {args.weeks} weeks: {total_pips:.1f}")
    print(f"Total realized pips (1/3 exits) over {args.weeks} weeks: {total_realized:.1f}")
    print(f"Total P/L over {args.weeks} weeks: £{total_profit:.2f}")


if __name__ == '__main__':
    main()
