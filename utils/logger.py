"""
utils/logger.py — Structured, levelled logger shared across the project.

Usage:
    from utils.logger import get_logger
    log = get_logger(__name__)
    log.info("Task started")
"""

import logging
import sys

from config import settings

_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_DATE_FMT = "%Y-%m-%dT%H:%M:%S"


def get_logger(name: str) -> logging.Logger:
    """
    Return a consistently configured logger.

    All loggers share a single StreamHandler; calling this function multiple
    times with the same name is safe and idempotent.
    """
    logger = logging.getLogger(name)

    if logger.handlers:
        return logger

    logger.setLevel(getattr(logging, settings.log_level.upper(), logging.INFO))

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter(_FORMAT, datefmt=_DATE_FMT))
    logger.addHandler(handler)
    logger.propagate = False

    return logger
