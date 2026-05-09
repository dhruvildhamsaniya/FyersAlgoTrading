from core.logger_setup import setup_logger
class EventLogger:
    def __init__(self, config):
        self.logger = setup_logger("EventLog", config)
    def log_entry(self, tid, dr, sy, pr):
        self.logger.info(f"[ENTRY] {tid} | {dr} | {sy} @ {pr}")
    def log_exit(self, tid, re, pn):
        self.logger.info(f"[EXIT] {tid} | {re} | PnL={pn}")
