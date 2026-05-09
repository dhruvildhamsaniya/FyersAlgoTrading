import os
import json
from datetime import datetime

class PositionManager:
    """
    Tracks open positions and realized daily PnL.
    State is persisted to disk so restarts do NOT reset the daily halt or PnL.
    """
    STATE_DIR = "state"
    STATE_FILE = os.path.join(STATE_DIR, "daily_state.json")

    def __init__(self, config):
        self.config = config
        self.positions = {}
        self.daily_pnl = 0.0
        os.makedirs(self.STATE_DIR, exist_ok=True)

    def load_state(self):
        """Load today's PnL and trade counter from disk. Returns (daily_pnl, trade_counter, halted)."""
        if not os.path.exists(self.STATE_FILE):
            return 0.0, 0, False
        try:
            with open(self.STATE_FILE, "r") as f:
                state = json.load(f)
            # Only restore if the state is from today
            if state.get("date") == datetime.now().strftime("%Y-%m-%d"):
                self.daily_pnl = state.get("daily_pnl", 0.0)
                return (
                    state.get("daily_pnl", 0.0),
                    state.get("trade_counter", 0),
                    state.get("halted", False),
                )
        except Exception:
            pass
        return 0.0, 0, False

    def save_state(self, trade_counter=0, halted=False):
        """Persist current daily state to disk."""
        try:
            state = {
                "date": datetime.now().strftime("%Y-%m-%d"),
                "daily_pnl": round(self.daily_pnl, 2),
                "trade_counter": trade_counter,
                "halted": halted,
            }
            tmp = self.STATE_FILE + ".tmp"
            with open(tmp, "w") as f:
                json.dump(state, f)
            os.replace(tmp, self.STATE_FILE)
        except Exception:
            pass

    def add_position(self, info):
        self.positions[info["trade_id"]] = info

    def close_position(self, info):
        if info["trade_id"] in self.positions:
            self.daily_pnl += info["pnl_amount"]
            del self.positions[info["trade_id"]]

    def get_summary(self):
        return {"daily_pnl": self.daily_pnl}
