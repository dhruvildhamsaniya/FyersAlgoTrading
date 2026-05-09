from core.logger_setup import setup_logger

class CandlePatternDetector:
    """Detects 3-candle breakout patterns (v8.1).
    
    LONG:  3 consecutive candles with rising highs AND rising lows,
           plus a gap (candle_1 low > candle_3 high).
    SHORT: Mirror of LONG.
    """
    def __init__(self, config):
        self.config = config
        self.logger = setup_logger("CandlePattern", config)
        self.max_height = config.get("strategy", {}).get("max_pattern_height", 50.0)

    def detect(self, candles):
        if len(candles) < 3:
            return None

        # candle_1 = most recent completed, candle_2 = one before, candle_3 = oldest
        c1, c2, c3 = candles[-1], candles[-2], candles[-3]

        pattern_high = max(c1["high"], c2["high"], c3["high"])
        pattern_low = min(c1["low"], c2["low"], c3["low"])
        total_height = pattern_high - pattern_low

        if total_height > self.max_height:
            return None

        # LONG: rising highs, rising lows, gap (c1 low > c3 high)
        if (c1["high"] > c2["high"] > c3["high"] and
            c1["low"] > c2["low"] > c3["low"] and
            c1["low"] > c3["high"]):
            return {
                "direction": "LONG",
                "candle_1": c1, "candle_2": c2, "candle_3": c3,
                "pattern_high": pattern_high, "pattern_low": pattern_low,
            }

        # SHORT: falling highs, falling lows, gap (c1 high < c3 low)
        if (c1["high"] < c2["high"] < c3["high"] and
            c1["low"] < c2["low"] < c3["low"] and
            c1["high"] < c3["low"]):
            return {
                "direction": "SHORT",
                "candle_1": c1, "candle_2": c2, "candle_3": c3,
                "pattern_high": pattern_high, "pattern_low": pattern_low,
            }

        return None
