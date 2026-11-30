"""Structured transition logging with no workflow content."""

import logging

logger = logging.getLogger("uvicorn.error").getChild("engine")
