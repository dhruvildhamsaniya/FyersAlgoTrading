import threading
import time
from collections import deque
from core.logger_setup import setup_logger

class Candle:
    def __init__(self, ts, price):
        self.timestamp = ts
        self.open = self.high = self.low = self.close = price
    def update(self, price):
        self.high = max(self.high, price)
        self.low = min(self.low, price)
        self.close = price
    def to_dict(self): return self.__dict__.copy()

class CandleBuilder:
    def __init__(self, config, symbol):
        self.config = config
        self.symbol = symbol
        self.logger = setup_logger("CandleBuilder", config)
        self.timeframe = config.get("candle", {}).get("timeframe_seconds", 5)
        self.candles = deque(maxlen=config.get("candle", {}).get("buffer_size", 500))
        self._lock = threading.RLock()  # RLock to prevent deadlock
        self._current_candle = None
        self._current_window = 0.0
        self._callbacks = []

    def register_candle_callback(self, cb): self._callbacks.append(cb)

    def on_tick(self, symbol, tick_data):
        if symbol != self.symbol: return
        price = tick_data.get("ltp", 0.0)
        if price <= 0: return
        now = time.time()
        win = now - (now % self.timeframe)
        with self._lock:
            if self._current_candle is None:
                self._current_window = win
                self._current_candle = Candle(win, price)
            elif win > self._current_window:
                comp = self._current_candle
                self.candles.append(comp)
                count = len(self.candles)
                self.logger.info(f"[CANDLE] #{count} | O:{comp.open:.2f} H:{comp.high:.2f} L:{comp.low:.2f} C:{comp.close:.2f}")
                lst = [c.to_dict() for c in self.candles]
                # Fire callbacks outside the lock to prevent deadlocks
                self._current_window = win
                self._current_candle = Candle(win, price)
                # Release lock before callbacks
                for cb in self._callbacks:
                    try: cb(comp.to_dict(), lst)
                    except Exception as e: self.logger.error(f"Candle callback error: {e}")
            else:
                self._current_candle.update(price)

    def start_timer(self):
        def loop():
            while True:
                now = time.time()
                nxt = (now - (now % self.timeframe)) + self.timeframe
                time.sleep(max(0.01, nxt - now))
                with self._lock:
                    if self._current_candle and time.time() - (time.time() % self.timeframe) > self._current_window:
                        price = self._current_candle.close
                # Call on_tick OUTSIDE the lock
                if self._current_candle:
                    self.on_tick(self.symbol, {"ltp": price})
        threading.Thread(target=loop, daemon=True).start()

    def stop(self): pass
