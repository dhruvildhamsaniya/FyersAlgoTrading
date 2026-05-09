import time
from core.logger_setup import setup_logger
from core.fyers_client import FyersClient

# ─────────────────────────────────────────────
# PAPER TRADER — simulates fills locally
# ─────────────────────────────────────────────
class PaperTrader:
    def __init__(self, config):
        self.logger = setup_logger("PaperTrader", config)
        self.slip = config.get("paper_trading", {}).get("slippage_points", 0.5)

    def place_order(self, symbol, qty, side, price):
        fill = price + self.slip if side == 1 else max(0.05, price - self.slip)
        self.logger.info(f"[PAPER] {symbol} {'BUY' if side == 1 else 'SELL'} {qty} @ {fill:.2f}")
        return {
            "status": "FILLED",
            "fill_price": fill,
            "execution_time": time.time(),
        }

    def exit_all(self):
        """No-op for paper mode — ExitManager handles it via on_tick."""
        pass


# ─────────────────────────────────────────────
# LIVE TRADER — places REAL orders via Fyers API
# ─────────────────────────────────────────────
class LiveTrader:
    def __init__(self, config):
        self.logger = setup_logger("LiveTrader", config)
        self.client = FyersClient(config)
        self.logger.warning("⚠️  LIVE TRADING MODE ACTIVE — Real money is at stake!")

    def place_order(self, symbol, qty, side, price):
        """Place a market order. Price arg is used for slippage logging only."""
        signal_time = time.time()
        result = self.client.place_market_order(symbol, qty, side)
        execution_time = time.time()

        if result and result.get("s") == "ok":
            fill = result.get("data", {}).get("message", price)
            self.logger.info(
                f"[LIVE] ORDER PLACED | {symbol} {'BUY' if side == 1 else 'SELL'} {qty}"
                f" | OrderId: {result.get('id', '?')}"
            )
            return {
                "status": "FILLED",
                "fill_price": price,  # actual fill comes from orderbook later
                "order_id": result.get("id", ""),
                "raw": result,
                "execution_time": execution_time,
            }
        else:
            error = result.get("message", "Unknown error") if result else "No response"
            self.logger.error(f"[LIVE] ORDER FAILED | {symbol} | Error: {error}")
            return {
                "status": "FAILED",
                "fill_price": price,
                "execution_time": execution_time,
                "error": error,
            }

    def exit_all(self):
        """Emergency: exit all open positions via Fyers API."""
        self.logger.warning("[LIVE] Exiting all positions via Fyers API...")
        result = self.client.exit_all_positions()
        self.logger.info(f"[LIVE] Exit all result: {result}")


# ─────────────────────────────────────────────
# FACTORY — reads mode from settings.yaml
# Change `mode: "paper"` → `mode: "live"` to go live
# ─────────────────────────────────────────────
def create_execution_engine(config):
    mode = config.get("mode", "paper").lower()
    if mode == "live":
        return LiveTrader(config)
    return PaperTrader(config)
