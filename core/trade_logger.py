"""
trade_logger.py — Production-grade Excel trade book with atomic saves.
"""

import os
import shutil
import tempfile
import threading
from datetime import datetime

from core.logger_setup import setup_logger

try:
    from openpyxl import Workbook, load_workbook
    from openpyxl.styles import Font, PatternFill, Alignment
except ImportError:
    raise ImportError("openpyxl required: pip install openpyxl")


PAPER_HEADERS = [
    "Trade No", "Date", "Signal Time", "Position", "Qty",
    "Nifty Entry", "Option Entry",
    "Nifty Exit", "Option Exit",
    "Exit Reason", "PnL", "Cumulative PnL",
]

LIVE_HEADERS = [
    "Trade No", "Date", "Signal Time",
    "Order Placing Time", "Execution Time", "Latency (ms)",
    "Position", "Qty",
    "Nifty Entry (Strategy)", "ATM Entry (Strategy)", "ATM Entry (Actual)", "Entry Slippage",
    "Nifty Exit (Strategy)", "ATM Exit (Strategy)", "ATM Exit (Actual)", "Exit Slippage",
    "Exit Reason", "PnL", "Cumulative PnL", "Total Slippage",
]


class TradeLogger:
    def __init__(self, config: dict):
        self.config = config
        self.logger = setup_logger("TradeLogger", config)

        log_cfg = config.get("logging", {})
        self.trade_log_dir = log_cfg.get("trade_log_dir", "trade_logs")
        os.makedirs(self.trade_log_dir, exist_ok=True)

        self._lock = threading.Lock()
        self._cumulative_pnl = 0.0
        self._mode = config.get("mode", "paper").lower()
        self._trade_counter = 0

        self._current_date = datetime.now().strftime("%Y-%m-%d")
        self._filepath = os.path.join(self.trade_log_dir, f"trades_{self._current_date}.xlsx")
        self._headers = LIVE_HEADERS if self._mode == "live" else PAPER_HEADERS
        self._ensure_file()

    def _ensure_file(self):
        """Create the file if it doesn't exist, safely."""
        if not os.path.exists(self._filepath):
            wb = Workbook()
            ws = wb.active
            ws.title = "Trades"
            hdr_font = Font(bold=True, size=11, color="FFFFFF")
            hdr_fill = PatternFill(start_color="2F5496", end_color="2F5496", fill_type="solid")
            hdr_align = Alignment(horizontal="center")
            for col, header in enumerate(self._headers, 1):
                cell = ws.cell(row=1, column=col, value=header)
                cell.font = hdr_font
                cell.fill = hdr_fill
                cell.alignment = hdr_align
            self._atomic_save(wb)
            self.logger.info(f"Trade log created: {self._filepath}")

    def _atomic_save(self, wb):
        """Save the workbook to a temporary file and move it to the destination (atomic on POSIX)."""
        temp_fd, temp_path = tempfile.mkstemp(dir=self.trade_log_dir, suffix=".tmp")
        os.close(temp_fd)
        try:
            wb.save(temp_path)
            os.replace(temp_path, self._filepath)
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

    def _safe_load_wb(self):
        """Attempt to load the workbook, creating a new one if corrupted."""
        try:
            return load_workbook(self._filepath)
        except Exception as e:
            self.logger.error(f"CORRUPTION DETECTED: {e}. Starting fresh file.")
            backup_name = self._filepath + f".corrupt_{int(datetime.now().timestamp())}"
            if os.path.exists(self._filepath):
                os.rename(self._filepath, backup_name)
            wb = Workbook()
            ws = wb.active
            ws.title = "Trades"
            for col, header in enumerate(self._headers, 1):
                ws.cell(row=1, column=col, value=header)
            return wb

    def _check_date_rollover(self):
        today = datetime.now().strftime("%Y-%m-%d")
        if today != self._current_date:
            self._current_date = today
            self._filepath = os.path.join(self.trade_log_dir, f"trades_{today}.xlsx")
            self._cumulative_pnl = 0.0
            self._trade_counter = 0
            self._ensure_file()

    def log_entry(self, trade_info: dict):
        with self._lock:
            self._check_date_rollover()
            try:
                self._trade_counter += 1
                wb = self._safe_load_wb()
                ws = wb.active
                now = datetime.now()
                direction = trade_info.get("direction", "")
                position = "CE" if direction == "LONG" else "PE"

                if self._mode == "live":
                    row = [
                        self._trade_counter, now.strftime("%Y-%m-%d"), now.strftime("%H:%M:%S.%f")[:-3],
                        "", "", "", position, trade_info.get("quantity", 0),
                        round(trade_info.get("spot_entry", 0), 2),
                        round(trade_info.get("option_entry", 0), 2),
                        round(trade_info.get("actual_price", 0), 2),
                        "", "", "", "", "", "", "", "", ""
                    ]
                else:
                    row = [
                        self._trade_counter, now.strftime("%Y-%m-%d"), now.strftime("%H:%M:%S"),
                        position, trade_info.get("quantity", 0),
                        round(trade_info.get("spot_entry", 0), 2),
                        round(trade_info.get("option_entry", 0), 2),
                        "", "", "", "", ""
                    ]
                ws.append(row)
                self._atomic_save(wb)
                self.logger.info(f"Logged ENTRY: {trade_info.get('trade_id', '')} (#{self._trade_counter})")
            except Exception as e:
                self.logger.error(f"Error logging entry: {e}")

    def log_exit(self, exit_info: dict):
        with self._lock:
            self._check_date_rollover()
            try:
                wb = self._safe_load_wb()
                ws = wb.active
                pnl = exit_info.get("pnl_amount", 0)
                self._cumulative_pnl += pnl
                row_idx = ws.max_row
                if row_idx < 2: return

                if self._mode == "live":
                    ws.cell(row=row_idx, column=13, value=round(exit_info.get("spot_exit", 0), 2))
                    ws.cell(row=row_idx, column=14, value=round(exit_info.get("exit_option_price", 0), 2))
                    ws.cell(row=row_idx, column=15, value=round(exit_info.get("exit_option_price", 0), 2))
                    ws.cell(row=row_idx, column=16, value=0)
                    ws.cell(row=row_idx, column=17, value=exit_info.get("exit_reason", ""))
                    ws.cell(row=row_idx, column=18, value=round(pnl, 2))
                    ws.cell(row=row_idx, column=19, value=round(self._cumulative_pnl, 2))
                    ws.cell(row=row_idx, column=20, value=0)
                else:
                    ws.cell(row=row_idx, column=8, value=round(exit_info.get("spot_exit", 0), 2))
                    ws.cell(row=row_idx, column=9, value=round(exit_info.get("exit_option_price", 0), 2))
                    ws.cell(row=row_idx, column=10, value=exit_info.get("exit_reason", ""))
                    ws.cell(row=row_idx, column=11, value=round(pnl, 2))
                    ws.cell(row=row_idx, column=12, value=round(self._cumulative_pnl, 2))

                self._atomic_save(wb)
                self.logger.info(f"Logged EXIT: {exit_info.get('trade_id', '')} | PnL={pnl:.2f}")
            except Exception as e:
                self.logger.error(f"Error logging exit: {e}")

    @property
    def running_pnl(self) -> float:
        return self._cumulative_pnl
