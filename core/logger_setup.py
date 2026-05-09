import os
import logging
from datetime import datetime
from logging.handlers import RotatingFileHandler

def setup_logger(name: str, config: dict) -> logging.Logger:
    log_cfg = config.get("logging", {})
    log_dir = log_cfg.get("log_dir", "logs")
    level_str = log_cfg.get("log_level", "INFO").upper()
    level = getattr(logging, level_str, logging.INFO)
    os.makedirs(log_dir, exist_ok=True)
    logger = logging.getLogger(name)
    logger.setLevel(level)
    if logger.handlers:
        return logger
    fmt = logging.Formatter("%(asctime)s | %(name)-20s | %(levelname)-7s | %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(fmt)
    logger.addHandler(console_handler)
    log_file = os.path.join(log_dir, f"{name}_{datetime.now().strftime('%Y-%m-%d')}.log")
    file_handler = RotatingFileHandler(log_file, maxBytes=5*1024*1024, backupCount=5)
    file_handler.setFormatter(fmt)
    logger.addHandler(file_handler)
    return logger
