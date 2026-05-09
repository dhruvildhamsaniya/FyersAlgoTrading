"""
Thin re-export so main.py imports stay unchanged.
The real implementation lives in core/trade_logger.py
"""
from core.trade_logger import TradeLogger

__all__ = ["TradeLogger"]
