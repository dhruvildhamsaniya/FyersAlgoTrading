import os, sys, time, signal, threading, yaml
from datetime import datetime, time as dt_time
from core.logger_setup import setup_logger
from core.fyers_client import FyersClient
from data.websocket_feed import WebSocketFeed
from data.candle_builder import CandleBuilder
from data.option_chain import OptionChainManager
from strategy.strategy_engine import StrategyEngine
from execution.paper_trader import create_execution_engine
from execution.position_manager import PositionManager
from logging_system.event_logger import EventLogger
from logging_system.trade_logger import TradeLogger
from risk.risk_manager import RiskManager

class TradingSystem:
    def __init__(self, config):
        self.config = config
        self.logger = setup_logger("Main", config)
        self._shutdown_event = threading.Event()
        self.ws_feed = WebSocketFeed(config)
        idx = config.get("instrument", {}).get("index_symbol", "NSE:NIFTY50-INDEX")
        self.candle_builder = CandleBuilder(config, symbol=idx)
        self.option_chain = OptionChainManager(config, websocket_feed=self.ws_feed)
        self.execution = create_execution_engine(config)
        self.position_manager = PositionManager(config)
        self.risk_manager = RiskManager(config)
        self.event_logger = EventLogger(config)
        self.trade_logger = TradeLogger(config)
        self.strategy = StrategyEngine(config, self.execution, self.option_chain, self.ws_feed, self.risk_manager)
        self.strategy.set_pnl_source(lambda: self.position_manager.daily_pnl)
        self.ws_feed.register_tick_callback(self.candle_builder.on_tick)
        self.ws_feed.register_tick_callback(self.strategy.on_tick)
        self.candle_builder.register_candle_callback(self.strategy.on_new_candle)
        self.strategy.register_trade_callback(self._on_trade_entry)
        self.strategy.register_exit_callback(self._on_trade_exit)
        # Live PnL config
        pnl_cfg = config.get("live_pnl", {})
        self._pnl_interval = pnl_cfg.get("check_interval_seconds", 1)
        self._pnl_stop_loss = pnl_cfg.get("daily_stop_loss", -700)
        # Restore daily state from disk (survives restarts)
        self._restore_daily_state()

    def _restore_daily_state(self):
        """Load today's PnL, trade counter, and halt flag from disk so restarts don't reset them."""
        from strategy.exit_manager import Trade
        saved_pnl, saved_counter, saved_halted = self.position_manager.load_state()
        if saved_counter > 0 or saved_pnl != 0.0:
            Trade._counter = saved_counter
            if saved_halted:
                self.risk_manager._halted = True
                self.risk_manager._halt_reason = f"Restored halt: daily PnL was {saved_pnl:.2f}"
            self.logger.info(
                f"RESTORED state | DailyPnL:{saved_pnl:.2f} | TradeCounter:T{saved_counter}"
                f" | Halted:{saved_halted}"
            )
        else:
            self.logger.info("No prior state for today — starting fresh")

    def _on_trade_entry(self, t):
        pnl = self.position_manager.daily_pnl
        if not self.risk_manager.can_enter_trade(pnl)[0]:
            return
        self.position_manager.add_position(t)
        direction = t["direction"]
        opt_sym = t["option_symbol"]
        opt_entry = t["option_entry"]
        self.logger.info(f"TRADE ENTERED | {direction} | {opt_sym} @ {opt_entry}")
        self.trade_logger.log_entry(t)

    def _on_trade_exit(self, e):
        from strategy.exit_manager import Trade
        self.position_manager.close_position(e)
        # Persist state after every exit so a restart sees the latest PnL and halt status
        self.position_manager.save_state(
            trade_counter=Trade._counter,
            halted=self.risk_manager._halted
        )
        tid = e["trade_id"]
        pnl_amt = e["pnl_amount"]
        self.logger.info(f"TRADE EXITED | {tid} | PnL: {pnl_amt:.2f}")
        self.trade_logger.log_exit(e)

    def start(self):
        self.logger.info("Initializing system...")
        self.option_chain.refresh_chain()
        idx = self.config["instrument"]["index_symbol"]
        opts = self.option_chain.get_option_symbols_around_atm()
        all_symbols = [idx] + opts
        self.logger.info(f"Connecting WS with {len(all_symbols)} symbols (1 index + {len(opts)} options)")
        # Pre-seed candle buffer with today's historical data so EMA is ready immediately
        self._preseed_candles(idx)
        self.ws_feed.connect(all_symbols)
        time.sleep(5)
        self.candle_builder.start_timer()
        self.strategy.start()
        self.logger.info("System LIVE - monitoring for patterns")
        self._run_loop()

    def _preseed_candles(self, symbol):
        """Fetch today's historical 5-min candles from Fyers and expand to 5-sec candles for EMA buffer."""
        try:
            fyers = FyersClient(self.config)
            today = datetime.now().strftime("%Y-%m-%d")
            data = {
                "symbol": symbol,
                "resolution": "5",
                "date_format": "1",
                "range_from": today,
                "range_to": today,
                "cont_flag": "1",
            }
            resp = fyers.fyers.history(data=data)
            if not resp or resp.get("s") != "ok":
                self.logger.warning(f"Historical data fetch failed: {resp}")
                return
            candles = resp.get("candles", [])
            if not candles:
                self.logger.warning("No historical candles returned")
                return

            from data.candle_builder import Candle
            timeframe = self.config.get("candle", {}).get("timeframe_seconds", 5)
            injected = 0

            for c in candles:
                # Fyers returns: [timestamp, open, high, low, close, volume]
                ts_base = c[0]
                o, h, l, cl = c[1], c[2], c[3], c[4]
                # Each 5-min candle = 300 seconds / 5-second timeframe = 60 sub-candles
                subs = 300 // timeframe
                for i in range(subs):
                    sub_ts = ts_base + i * timeframe
                    candle_obj = Candle(sub_ts, o)
                    candle_obj.high = h
                    candle_obj.low = l
                    candle_obj.close = cl
                    self.candle_builder.candles.append(candle_obj)
                    injected += 1

            self.logger.info(
                f"Pre-seeded {len(candles)} × 5-min candles → {injected} × {timeframe}-sec candles injected"
                f" | EMA buffer ready"
            )
        except Exception as e:
            self.logger.warning(f"Could not pre-seed candles (non-fatal): {e}")

    def _run_loop(self):
        last_status = 0
        last_pnl_check = 0
        while not self._shutdown_event.is_set():
            now = time.time()

            # --- Live PnL Monitor (every N seconds) ---
            if now - last_pnl_check >= self._pnl_interval:
                self._check_live_pnl()
                last_pnl_check = now

            # --- Status print (every 30s) ---
            if now - last_status > 30:
                self._print_status()
                last_status = now

            self.option_chain.auto_refresh()
            time.sleep(0.5)

    def _check_live_pnl(self):
        """Compute live PnL and halt if daily stop loss hit."""
        realized = self.position_manager.daily_pnl

        # Unrealized PnL from open positions
        unrealized = 0.0
        for tid, pos in self.position_manager.positions.items():
            opt_sym = pos.get("option_symbol", "")
            entry_price = pos.get("option_entry", 0.0)
            qty = pos.get("quantity", 0)
            current_price = self.ws_feed.get_ltp(opt_sym)
            if current_price > 0:
                direction = pos.get("direction", "LONG")
                if direction == "LONG":
                    unrealized += (current_price - entry_price) * qty
                else:
                    unrealized += (entry_price - current_price) * qty

        total_pnl = realized + unrealized

        if total_pnl <= self._pnl_stop_loss and not self.risk_manager._halted:
            from strategy.exit_manager import Trade
            self.risk_manager._halted = True
            self.risk_manager._halt_reason = f"Live PnL hit stop: {total_pnl:.2f}"
            self.logger.warning(f"⚠️ DAILY STOP | PnL: {total_pnl:.2f} <= {self._pnl_stop_loss} | HALTING NEW TRADES")
            self.strategy.force_exit_all()
            # Persist halt immediately so a restart won't un-halt the system
            self.position_manager.save_state(trade_counter=Trade._counter, halted=True)
            # In live mode: also hit the broker API to exit all open positions
            if hasattr(self.execution, "exit_all"):
                self.execution.exit_all()

    def _print_status(self):
        idx = self.config["instrument"]["index_symbol"]
        spot = self.ws_feed.get_ltp(idx)
        ce = self.option_chain.get_atm_ce_symbol()
        pe = self.option_chain.get_atm_pe_symbol()
        ce_ltp = self.ws_feed.get_ltp(ce) if ce else 0
        pe_ltp = self.ws_feed.get_ltp(pe) if pe else 0
        ws = "Y" if self.ws_feed.is_connected else "N"
        n = len(self.candle_builder.candles)
        pnl = self.position_manager.daily_pnl
        halted = "🔴" if self.risk_manager._halted else "🟢"
        self.logger.info(
            f"STATUS {halted} | Spot:{spot:.2f} | CE:{ce}={ce_ltp:.2f} | PE:{pe}={pe_ltp:.2f}"
            f" | Candles:{n} | PnL:{pnl:.2f} | WS:{ws}"
        )

    def shutdown(self):
        self._shutdown_event.set()
        self.ws_feed.disconnect()

def main():
    with open("config/settings.yaml") as f:
        cfg = yaml.safe_load(f)
    ts = TradingSystem(cfg)
    signal.signal(signal.SIGINT, lambda s, f: ts.shutdown())
    ts.start()

if __name__ == "__main__":
    main()
