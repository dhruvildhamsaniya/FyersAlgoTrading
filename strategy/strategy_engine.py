import time
import threading
from core.logger_setup import setup_logger
from strategy.candle_pattern import CandlePatternDetector
from strategy.ema_filter import EMAFilter
from strategy.entry_manager import EntryManager
from strategy.exit_manager import ExitManager

class StrategyEngine:
    def __init__(self, config, execution_engine, option_chain, websocket_feed, risk_manager=None):
        self.config = config
        self.logger = setup_logger("StrategyEngine", config)
        self.execution = execution_engine
        self.option_chain = option_chain
        self.ws_feed = websocket_feed
        self.risk_manager = risk_manager  # Gating entries BEFORE order placement
        self.detector = CandlePatternDetector(config)
        self.ema_filter = EMAFilter(config)
        self.entry_manager = EntryManager(config)
        self.exit_manager = ExitManager(config)
        self._trade_callbacks = []
        self._exit_callbacks = []
        self._stop_event = threading.Event()
        self._atr_value = 0.0
        self._atr_period = config.get("exit_logic", {}).get("atr_period", 14)
        self._get_daily_pnl = None  # Callable injected by TradingSystem

    def register_trade_callback(self, cb): self._trade_callbacks.append(cb)
    def register_exit_callback(self, cb): self._exit_callbacks.append(cb)
    def set_pnl_source(self, fn): self._get_daily_pnl = fn

    def on_new_candle(self, candle, all_candles):
        if self._stop_event.is_set(): return

        count = len(all_candles)
        spot = candle["close"]

        self._update_atr(all_candles)

        ema_mode = self.config.get("strategy", {}).get("ema_filter_mode", "No Filter")
        ema_period = self.config.get("strategy", {}).get("ema_period", 200)
        min_candles = ema_period if ema_mode == "EMA Filter" else 3

        if count < min_candles:
            self.logger.info(f"[DIAG] Buffering: {count}/{min_candles} | Spot: {spot:.2f}")
            return

        # Do NOT create new setups if a trade is already active
        if self.exit_manager.has_active_trade:
            return

        pattern = self.detector.detect(all_candles)
        if pattern:
            pass_filter, reason = self.ema_filter.check_filter_verbose(all_candles, pattern["direction"], pattern)
            if pass_filter:
                self.logger.info(f"[MATCH] {pattern['direction']} pattern | Filter: PASS | Creating setup")
                self.entry_manager.create_setup(pattern)
            else:
                self.logger.info(f"[REJECT] {pattern['direction']} pattern | EMA: {reason}")
        else:
            ema_val = self.ema_filter.get_current_ema(all_candles)
            self.logger.info(f"[DIAG] No Pattern | Spot:{spot:.2f} | EMA:{ema_val:.2f} | ATR:{self._atr_value:.2f} | Candles:{count}")

    def on_tick(self, symbol, tick_data):
        if self._stop_event.is_set(): return
        if symbol != self.config["instrument"]["index_symbol"]: return

        spot = tick_data.get("ltp") or tick_data.get("lp")
        if spot is None: return

        # Keep LTP cache fresh for active trade's option (ensures accurate exit PnL)
        t = self.exit_manager._active_trade
        if t and t.option_symbol:
            opt_ltp = self.ws_feed.get_ltp(t.option_symbol)
            if opt_ltp > 0:
                self.exit_manager.update_ltp(t.option_symbol, opt_ltp)

        # --- Check exits FIRST (always, regardless of trading hours) ---
        exits = self.exit_manager.check_exits(spot, self.ws_feed._price_store, self._atr_value)
        for e in exits:
            self.execution.place_order(e["option_symbol"], e["quantity"], -1, e["exit_option_price"])
            for cb in self._exit_callbacks: cb(e)

        # --- Gate entries: check trading rules BEFORE placing any order ---
        if self.exit_manager.has_active_trade:
            return

        # Check risk manager BEFORE checking entry setup
        if self.risk_manager:
            daily_pnl = self._get_daily_pnl() if self._get_daily_pnl else 0.0
            allowed, reason = self.risk_manager.can_enter_trade(daily_pnl)
            if not allowed:
                # Suppress noisy log — only log hour changes to avoid spam
                return

        setup = self.entry_manager.check_spot(spot)
        if not setup:
            return

        signal_time = time.time()
        opt_symbol = (self.option_chain.get_atm_ce_symbol(spot) if setup["action"] == "ENTER_LONG"
                      else self.option_chain.get_atm_pe_symbol(spot))
        opt_price = self.ws_feed.get_ltp(opt_symbol)
        if opt_price <= 0:
            self.logger.warning(f"[SKIP] No option price for {opt_symbol}")
            return

        order = self.execution.place_order(opt_symbol, self.config["instrument"]["quantity"], 1, opt_price)
        trade = self.exit_manager.add_trade(
            setup["setup"].direction, spot, opt_price, opt_symbol,
            setup["initial_sl_spot"], setup["risk_r"], self.config["instrument"]["quantity"]
        )
        trade.signal_time = signal_time
        trade.expected_price = spot
        trade.execution_time = order.get("execution_time", time.time())
        trade.actual_price = order.get("fill_price", opt_price)

        self.entry_manager.clear()

        info = trade.to_dict()
        latency_str = f" | Latency:{info.get('latency_ms', 0):.1f}ms | Slip:{info.get('slippage', 0):.2f}" if "latency_ms" in info else ""
        self.logger.info(f"[ENTRY] {info['direction']} | {opt_symbol} @ {opt_price:.2f}{latency_str}")
        for cb in self._trade_callbacks: cb(info)

    def _update_atr(self, candles):
        if len(candles) < self._atr_period + 1:
            return
        trs = []
        for i in range(-self._atr_period, 0):
            c = candles[i]
            prev_c = candles[i - 1]
            tr = max(
                c["high"] - c["low"],
                abs(c["high"] - prev_c["close"]),
                abs(c["low"] - prev_c["close"])
            )
            trs.append(tr)
        self._atr_value = sum(trs) / len(trs)

    def force_exit_all(self):
        exits = self.exit_manager.force_exit_all(self.ws_feed._price_store)
        for e in exits:
            self.execution.place_order(e["option_symbol"], e["quantity"], -1, e["exit_option_price"])
            for cb in self._exit_callbacks: cb(e)

    def start(self): self._stop_event.clear()
    def stop(self): self._stop_event.set()
