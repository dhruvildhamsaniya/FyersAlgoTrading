from datetime import datetime, time as dt_time
from core.logger_setup import setup_logger

class RiskManager:
    def __init__(self, config: dict):
        self.config = config
        self.logger = setup_logger("RiskManager", config)
        risk_cfg = config.get("risk", {})
        sched_cfg = config.get("schedule", {})
        self.daily_max_loss = risk_cfg.get("daily_max_loss", -1000)
        ntz = risk_cfg.get("no_trade_zone", {})
        self.no_trade_enabled = ntz.get("enabled", False)
        self.no_trade_start = self._parse_time(ntz.get("start", "13:00"))
        self.no_trade_end = self._parse_time(ntz.get("end", "13:30"))
        self.start_time = self._parse_time(sched_cfg.get("start_time", "09:30"))
        self.last_entry_time = self._parse_time(sched_cfg.get("last_entry_time", "15:15"))
        self.hard_exit_time = self._parse_time(sched_cfg.get("hard_exit_time", "15:25"))
        self._halted = False
        self._halt_reason = ""

    def _parse_time(self, time_str):
        parts = time_str.split(":")
        return dt_time(int(parts[0]), int(parts[1]))

    def check_daily_loss(self, current_pnl):
        if current_pnl <= self.daily_max_loss:
            self._halted = True
            self._halt_reason = f"Daily max loss hit: {current_pnl:.2f}"
            self.logger.warning(f"HALT: {self._halt_reason}")
            return True
        return False

    def is_no_trade_zone(self, now=None):
        if not self.no_trade_enabled: return False
        if now is None: now = datetime.now().time()
        return self.no_trade_start <= now <= self.no_trade_end

    def is_within_trading_hours(self, now=None):
        if now is None: now = datetime.now().time()
        return self.start_time <= now <= self.last_entry_time

    def is_hard_exit_time(self, now=None):
        if now is None: now = datetime.now().time()
        return now >= self.hard_exit_time

    def can_enter_trade(self, current_pnl):
        now = datetime.now().time()
        if self._halted: return False, self._halt_reason
        if self.check_daily_loss(current_pnl): return False, "Daily max loss"
        if not self.is_within_trading_hours(now): return False, "Outside trading hours"
        if self.is_no_trade_zone(now): return False, "No-trade zone"
        if self.is_hard_exit_time(now): return False, "Hard exit time"
        return True, "OK"
