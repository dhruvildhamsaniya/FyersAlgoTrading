import time
import threading
from datetime import datetime
from core.fyers_client import FyersClient
from core.logger_setup import setup_logger

class OptionChainManager:
    def __init__(self, config, websocket_feed=None):
        self.config = config
        self.logger = setup_logger("OptionChain", config)
        inst_cfg = config.get("instrument", {})
        self.index_symbol = inst_cfg.get("index_symbol", "NSE:NIFTY50-INDEX")
        self.strike_interval = inst_cfg.get("strike_interval", 50)
        self.strikes_range = inst_cfg.get("option_strikes_range", 15)
        self.ws_feed = websocket_feed
        self.fyers = FyersClient(config)
        self._atm_strike = 0
        self._selected_expiry = ""
        self._symbol_map = {}
        self._all_symbols = []
        self._lock = threading.Lock()
        self._last_refresh = 0
        self._refresh_interval = 300

    def refresh_chain(self):
        self._last_refresh = time.time()
        try:
            # Step 1: Get all expiries
            response = self.fyers.get_option_chain(self.index_symbol, self.strikes_range)
            if not response or response.get("s") != "ok":
                self.logger.error(f"Chain Fetch Failed: {response}")
                return False
            
            data = response.get("data", {})
            expiries = data.get("expiryData", [])
            today = datetime.now().date()

            # Step 2: Find the NEAREST expiry
            sorted_expiries = sorted(expiries, key=lambda x: datetime.strptime(x["date"], "%d-%m-%Y"))
            target_e = None
            for e in sorted_expiries:
                edt = datetime.strptime(e["date"], "%d-%m-%Y").date()
                if edt >= today:
                    target_e = e
                    break
            
            if not target_e:
                self.logger.error("No valid future expiries found")
                return False

            use_ts = target_e.get("expiry", "")
            use_date = target_e["date"]
            expiry_type = "MONTHLY" if target_e.get("expiry_flag") == "M" else "WEEKLY"

            self.logger.info(f"Using {expiry_type} Expiry: {use_date}")
            
            # Step 3: Fetch chain for that expiry
            response = self.fyers.get_option_chain(self.index_symbol, self.strikes_range, timestamp=use_ts)
            if not response or response.get("s") != "ok":
                self.logger.error(f"Specific chain fetch failed for {use_date}")
                return False
            
            data = response.get("data", {})
            options = data.get("optionsChain", [])
            
            with self._lock:
                self._selected_expiry = use_date
                new_map = {}
                all_syms = []
                for opt in options:
                    otype = opt.get("option_type")
                    symbol = opt.get("symbol", "")
                    strike = opt.get("strike_price")
                    ltp = opt.get("ltp", 0)
                    
                    if otype == "":
                        self._atm_strike = self._round_to_strike(ltp)
                        if self.ws_feed:
                            self.ws_feed.update_ltp(symbol, ltp)
                    elif otype in ("CE", "PE") and symbol and strike:
                        new_map[(int(strike), otype)] = symbol
                        all_syms.append(symbol)
                        # Pre-populate price store from API response
                        if self.ws_feed:
                            self.ws_feed.update_ltp(symbol, ltp)
                            
                self._symbol_map = new_map
                self._all_symbols = all_syms

            self.logger.info(f"Refreshed | Expiry: {use_date} | ATM: {self._atm_strike} | Symbols: {len(self._all_symbols)}")
            return True
            
        except Exception as e:
            self.logger.error(f"Chain error: {e}")
            return False

    def _round_to_strike(self, price):
        return int(round(price / self.strike_interval) * self.strike_interval)

    def get_atm_strike(self, spot_ltp=None):
        if spot_ltp and spot_ltp > 0:
            return self._round_to_strike(spot_ltp)
        if self.ws_feed:
            ltp = self.ws_feed.get_ltp(self.index_symbol)
            if ltp > 0:
                return self._round_to_strike(ltp)
        with self._lock:
            return self._atm_strike

    def get_atm_ce_symbol(self, spot_ltp=None):
        atm = self.get_atm_strike(spot_ltp)
        with self._lock:
            return self._symbol_map.get((atm, "CE"), "")

    def get_atm_pe_symbol(self, spot_ltp=None):
        atm = self.get_atm_strike(spot_ltp)
        with self._lock:
            return self._symbol_map.get((atm, "PE"), "")

    def get_option_symbols_around_atm(self):
        with self._lock:
            return list(self._all_symbols)

    def auto_refresh(self):
        if time.time() - self._last_refresh > self._refresh_interval:
            self.refresh_chain()

    @property
    def selected_expiry(self):
        with self._lock:
            return self._selected_expiry
