"""
position_manager.py — Track open positions and calculate P&L.

Maintains a real-time view of all positions with
realized and unrealized P&L tracking.
"""

from datetime import datetime
from core.logger_setup import setup_logger


class Position:
    """Represents a single position."""

    def __init__(
        self,
        trade_id: str,
        symbol: str,
        direction: str,
        entry_price: float,
        quantity: int,
        spot_entry: float,
    ):
        self.trade_id = trade_id
        self.symbol = symbol
        self.direction = direction
        self.entry_price = entry_price
        self.quantity = quantity
        self.spot_entry = spot_entry
        self.entry_time = datetime.now()

        # Exit info
        self.exit_price = 0.0
        self.exit_time = None
        self.exit_reason = ""
        self.is_open = True

    @property
    def unrealized_pnl(self) -> float:
        """Current unrealized P&L (set externally via current price)."""
        return self._unrealized_pnl

    @unrealized_pnl.setter
    def unrealized_pnl(self, value):
        self._unrealized_pnl = value

    @property
    def realized_pnl(self) -> float:
        if not self.is_open and self.exit_price > 0:
            return (self.exit_price - self.entry_price) * self.quantity
        return 0.0

    def close(self, exit_price: float, reason: str):
        self.exit_price = exit_price
        self.exit_reason = reason
        self.exit_time = datetime.now()
        self.is_open = False

    def to_dict(self) -> dict:
        return {
            "trade_id": self.trade_id,
            "symbol": self.symbol,
            "direction": self.direction,
            "entry_price": self.entry_price,
            "exit_price": self.exit_price,
            "quantity": self.quantity,
            "spot_entry": self.spot_entry,
            "entry_time": self.entry_time.isoformat() if self.entry_time else "",
            "exit_time": self.exit_time.isoformat() if self.exit_time else "",
            "exit_reason": self.exit_reason,
            "is_open": self.is_open,
            "realized_pnl": self.realized_pnl,
        }


class PositionManager:
    """
    Manages all positions, tracks P&L, and provides
    data for risk management and logging.
    """

    def __init__(self, config: dict):
        self.config = config
        self.logger = setup_logger("PositionManager", config)

        self.positions = {}  # trade_id -> Position
        self.total_realized_pnl = 0.0

    def add_position(self, trade_info: dict) -> Position:
        """Add a new position from a trade entry signal."""
        pos = Position(
            trade_id=trade_info["trade_id"],
            symbol=trade_info["option_symbol"],
            direction=trade_info["direction"],
            entry_price=trade_info["option_entry"],
            quantity=trade_info["quantity"],
            spot_entry=trade_info["spot_entry"],
        )
        pos._unrealized_pnl = 0.0
        self.positions[pos.trade_id] = pos
        self.logger.info(f"Position added: {pos.trade_id} {pos.symbol}")
        return pos

    def close_position(self, exit_info: dict):
        """Close a position from an exit signal."""
        trade_id = exit_info["trade_id"]
        pos = self.positions.get(trade_id)
        if pos and pos.is_open:
            pos.close(
                exit_price=exit_info["option_exit"],
                reason=exit_info["exit_reason"],
            )
            self.total_realized_pnl += pos.realized_pnl
            self.logger.info(
                f"Position closed: {trade_id} | "
                f"PnL={pos.realized_pnl:.2f} | "
                f"Total={self.total_realized_pnl:.2f}"
            )

    def update_unrealized(self, option_prices: dict):
        """Update unrealized P&L for all open positions."""
        for pos in self.positions.values():
            if pos.is_open:
                ltp = option_prices.get(pos.symbol, pos.entry_price)
                pos._unrealized_pnl = (ltp - pos.entry_price) * pos.quantity

    @property
    def open_positions(self) -> list:
        return [p for p in self.positions.values() if p.is_open]

    @property
    def closed_positions(self) -> list:
        return [p for p in self.positions.values() if not p.is_open]

    @property
    def total_unrealized_pnl(self) -> float:
        return sum(
            p._unrealized_pnl for p in self.positions.values()
            if p.is_open
        )

    @property
    def daily_pnl(self) -> float:
        return self.total_realized_pnl + self.total_unrealized_pnl

    def get_summary(self) -> dict:
        return {
            "open_count": len(self.open_positions),
            "closed_count": len(self.closed_positions),
            "realized_pnl": round(self.total_realized_pnl, 2),
            "unrealized_pnl": round(self.total_unrealized_pnl, 2),
            "daily_pnl": round(self.daily_pnl, 2),
        }
