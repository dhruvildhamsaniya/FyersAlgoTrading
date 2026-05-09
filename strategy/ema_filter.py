from core.logger_setup import setup_logger

class EMAFilter:
    """EMA-based trade filter (v8.1).
    
    Modes:
      - "No Filter": All patterns pass (bypass)
      - "EMA Filter": LONG requires pattern_high > EMA, SHORT requires pattern_low < EMA
    """
    def __init__(self, config):
        self.config = config
        self.logger = setup_logger("EMAFilter", config)
        self.p = config.get("strategy", {}).get("ema_period", 200)
        self.mode = config.get("strategy", {}).get("ema_filter_mode", "No Filter")

    def check_filter_verbose(self, candles, direction, pattern=None):
        # Bypass if disabled
        if self.mode == "No Filter":
            return True, "EMA Filter Disabled"

        if len(candles) < self.p + 1:
            return False, "Insufficient Candles for EMA"

        closes = [c["close"] for c in candles]
        ema = self._calc_ema(closes)
        ema_val = ema[-1]

        # v8.1 logic: check pattern extremes vs EMA (no slope)
        if pattern:
            p_high = pattern.get("pattern_high", candles[-1]["high"])
            p_low = pattern.get("pattern_low", candles[-1]["low"])
        else:
            p_high = candles[-1]["high"]
            p_low = candles[-1]["low"]

        if direction == "LONG":
            if p_high > ema_val:
                return True, "Passed"
            return False, f"Pattern High {p_high:.2f} <= EMA {ema_val:.2f}"
        else:
            if p_low < ema_val:
                return True, "Passed"
            return False, f"Pattern Low {p_low:.2f} >= EMA {ema_val:.2f}"

    def check_filter(self, candles, direction, pattern=None):
        passed, _ = self.check_filter_verbose(candles, direction, pattern)
        return passed

    def get_current_ema(self, candles):
        """Return current EMA value for diagnostics."""
        if len(candles) < self.p + 1:
            return 0.0
        closes = [c["close"] for c in candles]
        return self._calc_ema(closes)[-1]

    def _calc_ema(self, data):
        m = 2.0 / (self.p + 1)
        ema = [sum(data[:self.p]) / self.p]
        for v in data[self.p:]:
            ema.append((v - ema[-1]) * m + ema[-1])
        return [float("nan")] * (self.p - 1) + ema
