"""
risk_manager.py — Risk management and operational controls.

Implements from Automation.pdf:
- Daily max loss halt
- No-trade zones (time-based)
- Hard exit at 15:25
- Pre-entry validation
"""

from datetime import datetime, time as dt_time
from core.logger_setup import setup_logger


class RiskManager:
    """
    Centralized risk management.
    Called before every trade entry and periodically during the session.
    """

    def __init__(self, config: dict):
        self.config = config
        self.logger = setup_logger("RiskManager", config)

        risk_cfg = config.get("risk", {})
        sched_cfg = config.get("schedule", {})

        self.daily_max_loss = risk_cfg.get("daily_max_loss", -1000)

        # No-trade zone
        ntz = risk_cfg.get("no_trade_zone", {})
        self.no_trade_enabled = ntz.get("enabled", False)
        self.no_trade_start = self._parse_time(ntz.get("start", "13:00"))
        self.no_trade_end = self._parse_time(ntz.get("end", "13:30"))

        # Schedule
        self.start_time = self._parse_time(sched_cfg.get("start_time", "09:30"))
        self.last_entry_time = self._parse_time(
            sched_cfg.get("last_entry_time", "15:15")
        )
        self.hard_exit_time = self._parse_time(
            sched_cfg.get("hard_exit_time", "15:25")
        )

        # State
        self._halted = False
        self._halt_reason = ""

    def _parse_time(self, time_str: str) -> dt_time:
        """Parse 'HH:MM' string to datetime.time."""
        parts = time_str.split(":")
        return dt_time(int(parts[0]), int(parts[1]))

    def check_daily_loss(self, current_pnl: float) -> bool:
        """
        Check if daily max loss has been hit.

        Returns:
            True if trading should STOP.
        """
        if current_pnl <= self.daily_max_loss:
            self._halted = True
            self._halt_reason = (
                f"Daily max loss hit: {current_pnl:.2f} <= {self.daily_max_loss}"
            )
            self.logger.warning(f"HALT: {self._halt_reason}")
            return True
        return False

    def is_no_trade_zone(self, current_time: dt_time = None) -> bool:
        """Check if current time is in no-trade zone."""
        if not self.no_trade_enabled:
            return False

        if current_time is None:
            current_time = datetime.now().time()

        if self.no_trade_start <= current_time <= self.no_trade_end:
            return True
        return False

    def is_within_trading_hours(self, current_time: dt_time = None) -> bool:
        """Check if we are within allowed trading hours."""
        if current_time is None:
            current_time = datetime.now().time()

        return self.start_time <= current_time <= self.last_entry_time

    def is_hard_exit_time(self, current_time: dt_time = None) -> bool:
        """Check if it's time for hard exit (square off all)."""
        if current_time is None:
            current_time = datetime.now().time()

        return current_time >= self.hard_exit_time

    def can_enter_trade(self, current_pnl: float) -> tuple:
        """
        Combined pre-entry check.

        Returns:
            (can_enter: bool, reason: str)
        """
        now = datetime.now().time()

        if self._halted:
            return False, f"System halted: {self._halt_reason}"

        if self.check_daily_loss(current_pnl):
            return False, f"Daily max loss: {current_pnl:.2f}"

        if not self.is_within_trading_hours(now):
            return False, f"Outside trading hours ({self.start_time}-{self.last_entry_time})"

        if self.is_no_trade_zone(now):
            return False, f"No-trade zone ({self.no_trade_start}-{self.no_trade_end})"

        if self.is_hard_exit_time(now):
            return False, "Hard exit time reached"

        return True, "OK"

    def reset(self):
        """Reset halt state (for new trading day)."""
        self._halted = False
        self._halt_reason = ""
        self.logger.info("Risk manager reset for new session")

    @property
    def is_halted(self) -> bool:
        return self._halted

    @property
    def halt_reason(self) -> str:
        return self._halt_reason
