import threading
import time
from fyers_apiv3.FyersWebsocket.data_ws import FyersDataSocket
from core.logger_setup import setup_logger

class WebSocketFeed:
    def __init__(self, config):
        self.config = config
        self.logger = setup_logger("WebSocketFeed", config)
        self._socket = None
        self._connected = False
        self._price_store = {}
        self._callbacks = []
        self._symbols = []

    def register_tick_callback(self, cb):
        self._callbacks.append(cb)

    def update_ltp(self, symbol, ltp):
        """Update price store manually (used for pre-population from API)"""
        if symbol and ltp is not None:
            self._price_store[symbol] = float(ltp)
            if symbol.startswith("NSE:"):
                # Store without prefix as well for robust lookup
                self._price_store[symbol[4:]] = float(ltp)

    def get_ltp(self, symbol):
        return self._price_store.get(symbol, 0.0)

    @property
    def is_connected(self):
        return self._connected

    def connect(self, symbols):
        self._symbols = [s for s in symbols if s]
        acc_token = open("fyers_access_token.txt", "r").read().strip()
        client_id = open("fyers_client_id.txt", "r").read().strip()
        self.logger.info(f"Connecting with {len(self._symbols)} symbols")

        def on_open():
            self._connected = True
            self.logger.info(f"WS Connected! Subscribing to {len(self._symbols)} symbols INDIVIDUALLY...")
            for s in self._symbols:
                try:
                    self._socket.subscribe(symbols=[s], data_type="SymbolData")
                    time.sleep(0.05)
                except Exception as e:
                    self.logger.error(f"SDK Subscribe Error for {s}: {e}")
            self._socket.keep_running()
            self.logger.info("keep_running() active")

        def on_message(msg):
            if isinstance(msg, list):
                ticks = msg
            elif isinstance(msg, dict):
                ticks = [msg]
            else:
                return

            for tick in ticks:
                sym = tick.get("symbol") or tick.get("s")
                ltp = tick.get("ltp") or tick.get("lp")
                if sym and ltp is not None:
                    self.update_ltp(sym, ltp)
                    for cb in self._callbacks:
                        try:
                            cb(sym, tick)
                        except Exception as e:
                            self.logger.error(f"CB err: {e}")

        def on_error(err):
            self.logger.error(f"WS Error: {err}")

        def on_close(msg):
            self._connected = False
            self.logger.warning(f"WS Closed: {msg}")

        self._socket = FyersDataSocket(
            access_token=f"{client_id}:{acc_token}",
            log_path="logs/",
            litemode=True,
            write_to_file=False,
            reconnect=True,
            on_connect=on_open,
            on_close=on_close,
            on_error=on_error,
            on_message=on_message
        )
        self._socket.connect()

    def subscribe_additional(self, symbols):
        valid = [s for s in symbols if s]
        if self._connected and self._socket and valid:
            for s in valid:
                try:
                    self._socket.subscribe(symbols=[s], data_type="SymbolData")
                except Exception as e:
                    self.logger.error(f"SDK Sub Add Error: {e}")

    def disconnect(self):
        if self._socket:
            try:
                self._socket.close()
            except:
                pass
