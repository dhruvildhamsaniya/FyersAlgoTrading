from core.logger_setup import setup_logger

class StrategySetup:
    def __init__(self, direction, trigger, sl):
        self.direction = direction
        self.trigger = trigger
        self.sl = sl

class EntryManager:
    """Manages pending setups and entry triggers (v8.1).
    
    RULES (production-grade):
      - Only ONE pending setup at a time (old ones auto-cancelled)
      - After a trade is triggered, no new setups until cleared externally
    """
    def __init__(self, config):
        self.config = config
        self.logger = setup_logger("EntryManager", config)
        strat = config.get("strategy", {})
        self.offset = strat.get("entry_offset", 1.0)
        self.gap = strat.get("gap_limit", 2.0)
        self.sl_type = strat.get("sl_type", "Technical")
        self.fixed_sl_pts = strat.get("fixed_sl_points", 20.0)
        self.sl_buffer = strat.get("sl_buffer", 0.0)
        self.sl_source = strat.get("sl_source", "Candle 3")
        self.min_risk_mode = strat.get("min_risk_mode", "No Filter")
        self.min_risk_value = strat.get("min_risk_value", 5.0)
        self.invalidation_source = strat.get("invalidation_source", "Candle 1")
        self._pending = None  # Only ONE setup at a time

    def create_setup(self, pattern):
        """Create a pending setup. Replaces any existing pending setup."""
        c1 = pattern["candle_1"]
        c2 = pattern["candle_2"]
        c3 = pattern["candle_3"]
        direction = pattern["direction"]

        if direction == "LONG":
            entry_level = c1["high"] + self.offset
            sl = self._calc_sl_long(entry_level, c1, c2, c3)
            cancel_lvl = c1["low"] if self.invalidation_source == "Candle 1" else c2["low"]
        else:
            entry_level = c1["low"] - self.offset
            sl = self._calc_sl_short(entry_level, c1, c2, c3)
            cancel_lvl = c1["high"] if self.invalidation_source == "Candle 1" else c2["high"]

        if self._pending:
            self.logger.info(f"REPLACING old setup with new {direction}")

        self._pending = {
            "dir": direction,
            "trig": entry_level,
            "sl": sl,
            "cancel": cancel_lvl,
        }
        self.logger.info(f"SETUP | {direction} | Entry:{entry_level:.2f} | SL:{sl:.2f} | Cancel:{cancel_lvl:.2f}")

    def _calc_sl_long(self, entry, c1, c2, c3):
        if self.sl_type == "Fixed Points":
            return entry - self.fixed_sl_pts
        if self.sl_source == "Candle 3":
            return c3["low"] - self.sl_buffer
        elif self.sl_source == "Candle 2":
            return c2["low"] - self.sl_buffer
        return c1["low"] - self.sl_buffer

    def _calc_sl_short(self, entry, c1, c2, c3):
        if self.sl_type == "Fixed Points":
            return entry + self.fixed_sl_pts
        if self.sl_source == "Candle 3":
            return c3["high"] + self.sl_buffer
        elif self.sl_source == "Candle 2":
            return c2["high"] + self.sl_buffer
        return c1["high"] + self.sl_buffer

    def check_spot(self, spot):
        """Check if the pending setup triggers or invalidates. Returns at most one signal."""
        s = self._pending
        if s is None:
            return None

        # Invalidation check
        if s["dir"] == "LONG" and spot < s["cancel"]:
            self.logger.info(f"INVALIDATED LONG | Spot {spot:.2f} < Cancel {s['cancel']:.2f}")
            self._pending = None
            return None
        if s["dir"] == "SHORT" and spot > s["cancel"]:
            self.logger.info(f"INVALIDATED SHORT | Spot {spot:.2f} > Cancel {s['cancel']:.2f}")
            self._pending = None
            return None

        # Entry trigger check
        triggered = False
        if s["dir"] == "LONG" and spot >= s["trig"]:
            triggered = True
        elif s["dir"] == "SHORT" and spot <= s["trig"]:
            triggered = True

        if not triggered:
            return None

        # Gap limit check
        if abs(spot - s["trig"]) > self.gap:
            self.logger.info(f"GAP REJECT | Gap {abs(spot - s['trig']):.2f} > Limit {self.gap:.2f}")
            self._pending = None
            return None

        # Min risk filter
        risk = abs(s["trig"] - s["sl"])
        if self.min_risk_mode == "Min Points Filter" and risk < self.min_risk_value:
            self.logger.info(f"MIN RISK REJECT | Risk {risk:.2f} < Min {self.min_risk_value:.2f}")
            self._pending = None
            return None

        # Consume the setup (one-shot)
        self._pending = None
        return {
            "action": "ENTER_" + s["dir"],
            "spot_price": spot,
            "initial_sl_spot": s["sl"],
            "risk_r": risk,
            "setup": StrategySetup(s["dir"], s["trig"], s["sl"]),
        }

    def clear(self):
        """Cancel any pending setup."""
        self._pending = None
