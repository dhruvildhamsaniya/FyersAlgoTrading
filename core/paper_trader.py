"""
paper_trader.py — Simulated order execution for paper trading.

Simulates market orders using current LTP ± configurable slippage.
Same interface as live_trader for seamless mode switching.
"""

import time
from datetime import datetime
from core.logger_setup import setup_logger


class PaperTrader:
    """
    Simulated order engine for paper trading.
    Tracks virtual orders, positions, and P&L.
    """

    def __init__(self, config: dict):
        self.config = config
        self.logger = setup_logger("PaperTrader", config)

        paper_cfg = config.get("paper_trading", {})
        self.slippage = paper_cfg.get("slippage_points", 0.5)

        # Virtual order book
        self.orders = []
        self._order_counter = 0

    def place_order(
        self,
        symbol: str,
        qty: int,
        side: int,
        entry_price: float = 0.0,
    ) -> dict:
        """
        Simulate a market order.

        Args:
            symbol: Option symbol string
            qty: Quantity
            side: 1 = BUY, -1 = SELL
            entry_price: Current LTP (used as fill price ± slippage)

        Returns:
            Order result dict
        """
        self._order_counter += 1
        order_id = f"PAPER_{self._order_counter:06d}"

        # Simulate slippage
        if side == 1:  # BUY
            fill_price = entry_price + self.slippage
        else:  # SELL
            fill_price = max(0.05, entry_price - self.slippage)

        order = {
            "order_id": order_id,
            "symbol": symbol,
            "qty": qty,
            "side": "BUY" if side == 1 else "SELL",
            "order_type": "MARKET",
            "fill_price": round(fill_price, 2),
            "status": "FILLED",
            "timestamp": datetime.now().isoformat(),
            "mode": "PAPER",
        }

        self.orders.append(order)
        self.logger.info(
            f"[PAPER] Order {order_id}: {order['side']} {qty}x {symbol} "
            f"@ {fill_price:.2f} (slippage: {self.slippage})"
        )

        return order

    def get_orders(self) -> list:
        """Get all paper orders."""
        return self.orders.copy()


class LiveTrader:
    """
    Real order execution via Fyers API.
    Same interface as PaperTrader.
    """

    def __init__(self, config: dict):
        self.config = config
        self.logger = setup_logger("LiveTrader", config)

        from core.fyers_client import FyersClient
        self.fyers = FyersClient(config)

        self.orders = []

    def place_order(
        self,
        symbol: str,
        qty: int,
        side: int,
        entry_price: float = 0.0,
    ) -> dict:
        """
        Place a real market order via Fyers API.

        Args:
            symbol: Fyers symbol string (e.g., "NSE:NIFTY2542524000CE")
            qty: Quantity
            side: 1 = BUY, -1 = SELL
            entry_price: Not used for market orders (informational)

        Returns:
            Fyers order response dict
        """
        self.logger.info(
            f"[LIVE] Placing: {'BUY' if side == 1 else 'SELL'} "
            f"{qty}x {symbol}"
        )

        result = self.fyers.place_market_order(
            symbol=symbol,
            qty=qty,
            side=side,
            product_type="INTRADAY",
        )

        order = {
            "symbol": symbol,
            "qty": qty,
            "side": "BUY" if side == 1 else "SELL",
            "order_type": "MARKET",
            "status": result.get("s", "error"),
            "order_id": result.get("id", ""),
            "message": result.get("message", ""),
            "timestamp": datetime.now().isoformat(),
            "mode": "LIVE",
            "raw_response": result,
        }

        self.orders.append(order)

        if result.get("s") == "ok":
            self.logger.info(
                f"[LIVE] Order placed: {result.get('id', 'N/A')}"
            )
        else:
            self.logger.error(
                f"[LIVE] Order FAILED: {result.get('message', 'Unknown error')}"
            )

        return order

    def get_orders(self) -> list:
        return self.orders.copy()


def create_execution_engine(config: dict):
    """
    Factory function: returns PaperTrader or LiveTrader
    based on config['mode'].
    """
    mode = config.get("mode", "paper").lower()
    if mode == "live":
        return LiveTrader(config)
    else:
        return PaperTrader(config)
