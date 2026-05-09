import os
import time
import threading
from fyers_apiv3 import fyersModel
from core.logger_setup import setup_logger

class FyersClient:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls, config=None):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def __init__(self, config=None):
        if self._initialized: return
        self._initialized = True
        self.config = config or {}
        self.logger = setup_logger("FyersClient", self.config)
        fyers_cfg = self.config.get("fyers", {})
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        cid_file = os.path.join(project_root, fyers_cfg.get("client_id_file", "fyers_client_id.txt"))
        tok_file = os.path.join(project_root, fyers_cfg.get("access_token_file", "fyers_access_token.txt"))
        try:
            with open(cid_file) as f: self.client_id = f.read().strip()
            with open(tok_file) as f: self.access_token = f.read().strip()
        except FileNotFoundError as e:
            self.logger.error(f"Credential file not found: {e.filename}")
            raise SystemExit(1)
        self.fyers = fyersModel.FyersModel(client_id=self.client_id, token=self.access_token, is_async=False, log_path=fyers_cfg.get("log_path", ""))
        self.logger.info(f"FyersClient initialized for {self.client_id}")

    def _retry(self, func, *args, max_retries=3, delay=1.0, **kwargs):
        for attempt in range(max_retries):
            try:
                result = func(*args, **kwargs)
                if isinstance(result, dict) and result.get("s") == "error":
                    if attempt < max_retries - 1:
                        time.sleep(delay * (2 ** attempt))
                        continue
                return result
            except Exception as e:
                if attempt < max_retries - 1:
                    time.sleep(delay * (2 ** attempt))
                else:
                    raise
        return None

    def get_quotes(self, symbols):
        return self._retry(self.fyers.quotes, data={"symbols": ",".join(symbols)})

    def get_option_chain(self, symbol, strike_count=15, timestamp=""):
        data = {"symbol": symbol, "strikecount": strike_count, "timestamp": timestamp, "greeks": "1"}
        return self._retry(self.fyers.optionchain, data=data)

    def place_market_order(self, symbol, qty, side, product_type="INTRADAY"):
        data = {
            "symbol": symbol,
            "qty": qty,
            "type": 2,
            "side": side,
            "productType": product_type,
            "limitPrice": 0,
            "stopPrice": 0,
            "validity": "DAY",
            "disclosedQty": 0,
            "offlineOrder": False
        }
        self.logger.info(f"Placing order: {symbol} qty={qty} side={'BUY' if side == 1 else 'SELL'}")
        return self._retry(self.fyers.place_order, data=data)

    def get_positions(self): return self._retry(self.fyers.positions)
    def get_orderbook(self): return self._retry(self.fyers.orderbook)
    def exit_position(self, pid): return self._retry(self.fyers.exit_positions, data={"id": pid})
    def exit_all_positions(self): return self._retry(self.fyers.exit_positions, data={})
    def get_funds(self): return self._retry(self.fyers.funds)
    def get_profile(self): return self._retry(self.fyers.get_profile)
