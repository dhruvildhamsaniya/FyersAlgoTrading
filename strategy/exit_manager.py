import time
from core.logger_setup import setup_logger

class Trade:
    _counter = 0  # Class-level monotonic counter — set by main.py on load

    def __init__(self, direction, spot_e, opt_e, opt_s, sl_s, risk_r, qty):
        Trade._counter += 1
        self.trade_id = f"T{Trade._counter}"
        self.direction = direction
        self.spot_entry = spot_e
        self.option_entry = opt_e
        self.option_symbol = opt_s
        self.initial_sl_spot = sl_s
        self.current_sl_spot = sl_s
        self.risk_r = risk_r
        self.quantity = qty
        self.is_active = True
        self.rr_triggered = False
        self.spot_exit = 0.0
        self.option_exit = 0.0
        # Latency tracking
        self.signal_time = 0.0
        self.expected_price = 0.0
        self.execution_time = 0.0
        self.actual_price = 0.0

    def to_dict(self):
        d = self.__dict__.copy()
        if self.execution_time > 0 and self.signal_time > 0:
            d["latency_ms"] = round((self.execution_time - self.signal_time) * 1000, 2)
            d["slippage"] = round(self.actual_price - self.expected_price, 2)
        return d


class ExitManager:
    """Manages exits with ATR + RR dual-mode trailing (v8.1).
    Production-grade: monotonic IDs, proper exit pricing via LTP cache, max 1 trade.
    """
    def __init__(self, config):
        self.config = config
        self.logger = setup_logger("ExitManager", config)
        exit_cfg = config.get("exit_logic", {})
        self.mode = exit_cfg.get("mode", "Fixed Point + ATR")
        self.x_trigger_rr = exit_cfg.get("x_trigger_rr", 1.0)
        self.y_target_rr = exit_cfg.get("y_target_rr", 0.0)
        self.atr_period = exit_cfg.get("atr_period", 14)
        self.atr_multiplier = exit_cfg.get("atr_multiplier", 2.0)
        self._active_trade = None        # Only ONE trade at a time
        self._last_known_ltp = {}        # symbol -> last seen LTP (for accurate exit PnL)

    @property
    def has_active_trade(self):
        return self._active_trade is not None

    def update_ltp(self, symbol, price):
        """Called on every relevant tick to keep LTP cache fresh for active option."""
        if price and price > 0:
            self._last_known_ltp[symbol] = price

    def add_trade(self, direction, spot_e, opt_e, opt_s, sl_s, risk_r, qty):
        t = Trade(direction, spot_e, opt_e, opt_s, sl_s, risk_r, qty)
        self._active_trade = t
        # Seed the LTP cache with entry price so we always have a fallback
        self._last_known_ltp[opt_s] = opt_e
        return t

    def check_exits(self, spot, opt_prices, atr_value=0.0):
        """Check the single active trade for exit. Returns list of 0 or 1 exit signals."""
        t = self._active_trade
        if t is None or not t.is_active:
            return []

        # Keep LTP cache updated on every tick
        ltp_from_store = opt_prices.get(t.option_symbol, 0.0)
        if ltp_from_store > 0:
            self._last_known_ltp[t.option_symbol] = ltp_from_store

        # Update trailing SL
        self._update_trail(t, spot, atr_value)

        # Check SL hit
        is_sl = False
        if t.direction == "LONG" and spot <= t.current_sl_spot:
            is_sl = True
        elif t.direction == "SHORT" and spot >= t.current_sl_spot:
            is_sl = True

        if is_sl:
            t.is_active = False
            t.spot_exit = spot
            # Use best available price: live store → cached LTP → entry price fallback
            best_ltp = ltp_from_store if ltp_from_store > 0 else self._last_known_ltp.get(t.option_symbol, 0.0)
            t.option_exit = best_ltp if best_ltp > 0 else t.option_entry
            reason = "TRAIL" if t.rr_triggered else "SL"
            sig = self._build_exit_signal(t, reason)
            self._active_trade = None
            return [sig]

        return []

    def _update_trail(self, t, spot, atr_value):
        is_long = t.direction == "LONG"
        entry = t.spot_entry
        risk = t.risk_r

        if atr_value > 0:
            atr_stop = (spot - atr_value * self.atr_multiplier) if is_long else (spot + atr_value * self.atr_multiplier)
        else:
            atr_stop = t.current_sl_spot

        if self.mode == "Fixed Point + ATR":
            if self.x_trigger_rr > 0:
                trigger_price = (entry + risk * self.x_trigger_rr) if is_long else (entry - risk * self.x_trigger_rr)
                if (is_long and spot >= trigger_price) or (not is_long and spot <= trigger_price) or t.rr_triggered:
                    t.rr_triggered = True
                    stage_sl = (entry + risk * self.y_target_rr) if is_long else (entry - risk * self.y_target_rr)
                    if is_long:
                        t.current_sl_spot = max(t.current_sl_spot, stage_sl)
                    else:
                        t.current_sl_spot = min(t.current_sl_spot, stage_sl)

            if is_long:
                new_sl = max(t.current_sl_spot, atr_stop)
            else:
                new_sl = min(t.current_sl_spot, atr_stop)
        else:
            if is_long:
                new_sl = max(t.current_sl_spot, atr_stop)
            else:
                new_sl = min(t.current_sl_spot, atr_stop)

        if is_long and new_sl > t.current_sl_spot:
            self.logger.info(f"SL TRAIL | {t.trade_id} | {t.current_sl_spot:.2f} → {new_sl:.2f}")
            t.current_sl_spot = new_sl
        elif not is_long and new_sl < t.current_sl_spot:
            self.logger.info(f"SL TRAIL | {t.trade_id} | {t.current_sl_spot:.2f} → {new_sl:.2f}")
            t.current_sl_spot = new_sl

    def _build_exit_signal(self, t, reason):
        if t.direction == "LONG":
            pnl = (t.option_exit - t.option_entry) * t.quantity
        else:
            pnl = (t.option_entry - t.option_exit) * t.quantity

        self.logger.info(
            f"EXIT | {t.trade_id} | {t.direction} | Reason:{reason}"
            f" | SpotExit:{t.spot_exit:.2f} | OptEntry:{t.option_entry:.2f}"
            f" | OptExit:{t.option_exit:.2f} | PnL:{pnl:.2f}"
        )
        return {
            "trade_id": t.trade_id,
            "trade": t,
            "direction": t.direction,
            "option_symbol": t.option_symbol,
            "exit_reason": reason,
            "exit_option_price": t.option_exit,
            "spot_exit": t.spot_exit,
            "spot_entry": t.spot_entry,
            "option_entry": t.option_entry,
            "initial_sl": t.initial_sl_spot,
            "risk_r": t.risk_r,
            "quantity": t.quantity,
            "pnl_amount": pnl,
        }

    def force_exit_all(self, prices):
        t = self._active_trade
        if t is None:
            return []
        ltp = prices.get(t.option_symbol, 0.0)
        best_ltp = ltp if ltp > 0 else self._last_known_ltp.get(t.option_symbol, 0.0)
        t.is_active = False
        t.option_exit = best_ltp if best_ltp > 0 else t.option_entry
        t.spot_exit = 0.0
        sig = self._build_exit_signal(t, "FORCE")
        self._active_trade = None
        return [sig]
