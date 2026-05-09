"""
event_logger.py — System event logging.

Logs all system events: connections, patterns, entries, exits, errors.
Uses core.logger_setup with rotating files.
"""

import os
from datetime import datetime
from core.logger_setup import setup_logger


class EventLogger:
    """
    Logs system events to file. Provides structured event logging
    for monitoring and debugging.
    """

    def __init__(self, config: dict):
        self.config = config
        self.logger = setup_logger("EventLog", config)

    def log_connection(self, status: str, details: str = ""):
        self.logger.info(f"[CONNECTION] {status} | {details}")

    def log_pattern(self, direction: str, details: str = ""):
        self.logger.info(f"[PATTERN] {direction} detected | {details}")

    def log_entry(self, trade_id: str, direction: str, symbol: str, price: float):
        self.logger.info(
            f"[ENTRY] {trade_id} | {direction} | {symbol} @ {price:.2f}"
        )

    def log_exit(
        self,
        trade_id: str,
        reason: str,
        pnl: float,
    ):
        self.logger.info(
            f"[EXIT] {trade_id} | {reason} | PnL={pnl:.2f}"
        )

    def log_risk(self, event: str, details: str = ""):
        self.logger.warning(f"[RISK] {event} | {details}")

    def log_error(self, module: str, error: str):
        self.logger.error(f"[ERROR] {module} | {error}")

    def log_system(self, event: str, details: str = ""):
        self.logger.info(f"[SYSTEM] {event} | {details}")
