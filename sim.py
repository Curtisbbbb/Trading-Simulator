from dataclasses import dataclass
from typing import Optional, List, Dict, Any


@dataclass
class TradeSignal:
    instrument: str
    direction: str  # 'BUY' or 'SELL'
    entry: float
    tp1: float
    tp2: float
    tp3: float
    sl: float
    outcome: Optional[str] = None  # 'TP1','TP2','TP3','SL_BEFORE_TP1','SL_AFTER_TP1'


class Simulator:
    def __init__(self, pip_size: float = 0.1, demo_trade: Optional[Dict[str, Any]] = None, demo_lot: float = 0.02):
        """
        pip_size: price units per pip (for XAU use 0.1 because 3000->3010 == 100 pips)
        demo_trade: optional dict with keys 'entry','exit','loss_amount' (negative for loss) and optional 'lot'
        demo_lot: default lot used for demo trade if not provided
        """
        self.pip_size = float(pip_size)
        self.demo_lot = float(demo_lot)
        self.per_pip_value_demo: Optional[float] = None

        if demo_trade:
            try:
                entry = float(demo_trade["entry"])
                exitp = float(demo_trade["exit"])
                loss = float(demo_trade["loss_amount"])  # negative for loss
                demo_lot = float(demo_trade.get("lot", self.demo_lot))
                pips = abs(entry - exitp) / self.pip_size
                if pips <= 0:
                    raise ValueError("demo trade has zero pip difference")
                self.per_pip_value_demo = abs(loss) / pips
                self.demo_lot = demo_lot
            except Exception:
                self.per_pip_value_demo = None

    def pip_distance(self, entry: float, target: float, direction: str) -> float:
        """Return positive pips from entry to target in units of pips (always non-negative)."""
        if direction.upper() == "BUY":
            return max(0.0, (target - entry) / self.pip_size)
        else:
            return max(0.0, (entry - target) / self.pip_size)

    def pip_value_for_lot(self, lot: float) -> float:
        """Return currency value per pip for given lot, derived from demo trade calibration."""
        if self.per_pip_value_demo is None:
            raise RuntimeError("Demo trade not provided or invalid; cannot derive per-pip value. Provide demo_trade with entry, exit, loss_amount and optional lot.")
        return self.per_pip_value_demo * (lot / self.demo_lot)

    def simulate_signal(self, sig: TradeSignal, lot: float) -> Dict[str, Any]:
        """Simulate a single detailed signal using 1/3 exits and BE after TP1.

        Outcome meaning:
          - 'TP3' : price reached TP3 (all 3 exits hit)
          - 'TP2' : reached TP2 (first two 1/3 exited); last 1/3 at BE
          - 'TP1' : only TP1 reached; remaining 2/3 at BE
          - 'SL_BEFORE_TP1' : SL hit before any TP
          - 'SL_AFTER_TP1' : SL hit after TP1 but SL moved to BE, so remaining 2/3 exit at BE (net 0)
        If sig.outcome is None, assume TP3.
        """
        direction = sig.direction.upper()
        pip_to_tp1 = self.pip_distance(sig.entry, sig.tp1, direction)
        pip_to_tp2 = self.pip_distance(sig.entry, sig.tp2, direction)
        pip_to_tp3 = self.pip_distance(sig.entry, sig.tp3, direction)
        pip_to_sl = self.pip_distance(sig.entry, sig.sl, "BUY" if direction == "SELL" else "SELL")

        outcome = (sig.outcome or "TP3").upper()
        pip_value = self.pip_value_for_lot(lot)

        realized_pips = 0.0
        note = ""
        if outcome == "TP3":
            realized_pips = pip_to_tp3
            note = "TP1/TP2/TP3 all hit"
        elif outcome == "TP2":
            realized_pips = (pip_to_tp1 * (1/3.0)) + ((pip_to_tp2 - pip_to_tp1) * (1/3.0))
            note = "TP2 hit; last 1/3 at BE"
        elif outcome == "TP1":
            realized_pips = pip_to_tp1 * (1/3.0)
            note = "Only TP1 hit; rest at BE"
        elif outcome in ("SL", "SL_BEFORE_TP1"):
            realized_pips = -pip_to_sl
            note = "Stopped at SL before TP1"
        elif outcome == "SL_AFTER_TP1":
            # After TP1, SL moved to BE — remaining 2/3 exit at BE -> only 1/3 realized
            realized_pips = pip_to_tp1 * (1/3.0)
            note = "SL after TP1 (remaining closed at BE)"
        else:
            note = f"Unknown outcome '{outcome}', assuming TP3"
            realized_pips = pip_to_tp3

        profit = realized_pips * pip_value

        return {
            "instrument": sig.instrument,
            "direction": direction,
            "entry": sig.entry,
            "tp1": sig.tp1,
            "tp2": sig.tp2,
            "tp3": sig.tp3,
            "sl": sig.sl,
            "outcome": outcome,
            "realized_pips": realized_pips,
            "pip_value": pip_value,
            "profit": profit,
            "note": note,
        }

    def realized_from_reported(
        self, reported_pips: float, tp1: float = 65.0, tp2: float = 150.0, tp3: float = 340.0
    ) -> Dict[str, Any]:
        """Convert the trader-reported pip distance into realized pip value under the 1/3 exit model."""
        reported = float(reported_pips)
        if reported <= 0:
            return {"hit": "SL", "reported": -abs(tp1), "realized": -abs(tp1)}
        if reported <= tp1:
            return {"hit": "TP1", "reported": reported, "realized": reported / 3.0}
        if reported <= tp2:
            return {"hit": "TP2", "reported": reported, "realized": (tp1 + min(reported, tp2)) / 3.0}
        if reported < tp3:
            return {"hit": "TP2", "reported": reported, "realized": (tp1 + tp2) / 3.0}
        if reported == tp3:
            return {"hit": "TP3", "reported": reported, "realized": (tp1 + tp2 + tp3) / 3.0}
        return {"hit": "TP3+", "reported": reported, "realized": (tp1 + tp2 + reported) / 3.0}

    def simulate_weekly_pips(self, weekly_pips: List[float], lot: float) -> Dict[str, Any]:
        """Simulate a week given a list of per-trade pips the trader reported (already realized)."""
        pip_value = self.pip_value_for_lot(lot)
        rows = []
        total_reported = 0.0
        total_realized = 0.0
        total_profit = 0.0
        for i, p in enumerate(weekly_pips, start=1):
            calc = self.realized_from_reported(p)
            profit = calc["realized"] * pip_value
            rows.append({
                "trade": i,
                "pips": calc["reported"],
                "hit": calc["hit"],
                "realized_pips": calc["realized"],
                "profit": profit,
            })
            total_reported += calc["reported"]
            total_realized += calc["realized"]
            total_profit += profit
        return {"rows": rows, "total_pips": total_reported, "total_realized_pips": total_realized, "total_profit": total_profit}


def parse_signal_text(text: str) -> TradeSignal:
    """Parse a simple signal text like: 'GOLD BUY 3548-3549 TP 3555 TP 3561 TP 3570 SL 3542'
    This is a minimal parser for convenience in demos.
    """
    parts = text.replace('–', '-').replace('—', '-').split()
    instr = parts[0]
    direction = parts[1]
    # find the entry range/dash
    entry_part = parts[2]
    if '-' in entry_part:
        a, b = entry_part.split('-')
        entry = (float(a) + float(b)) / 2.0
    else:
        entry = float(entry_part)

    # find TP and SL values
    tps = []
    sl = None
    for i, p in enumerate(parts[3:], start=3):
        if p.upper().startswith('TP'):
            # next token is the level
            try:
                tps.append(float(parts[i+1]))
            except Exception:
                pass
        if p.upper().startswith('SL'):
            try:
                sl = float(parts[i+1])
            except Exception:
                pass

    # fallback if we didn't find TP tokens: find numeric tokens after entry
    if len(tps) < 3:
        nums = [float(x) for x in parts[3:] if _is_number(x)]
        # try to pick first 3 numbers as TP1..TP3 and last as SL
        if len(nums) >= 4:
            tps = nums[:3]
            sl = nums[3]

    if len(tps) < 3 or sl is None:
        raise ValueError(f"Could not parse full TP/SL from signal: {text}")

    return TradeSignal(instrument=instr, direction=direction, entry=entry, tp1=tps[0], tp2=tps[1], tp3=tps[2], sl=sl)


def _is_number(s: str) -> bool:
    try:
        float(s)
        return True
    except Exception:
        return False


if __name__ == '__main__':
    print('Run run_weekly.py for a weekly simulation demo')
