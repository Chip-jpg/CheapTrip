from __future__ import annotations

import logging
import os
import sys
import traceback
from typing import Any

import structlog

from config import get_settings
from utils.masking import mask_secrets

_format = logging.Handler.format


def _masked_format(handler: logging.Handler, record: logging.LogRecord) -> str:
    return mask_secrets(_format(handler, record))


def _masked_handle_error(handler: logging.Handler, record: logging.LogRecord) -> None:
    """A line that can't be written goes to stderr, as logging does, with its keys masked."""
    if not logging.raiseExceptions or not sys.stderr:
        return
    try:
        sys.stderr.write(mask_secrets(
            f"--- Logging error ---\n{traceback.format_exc()}"
            f"Logger: {record.name}\nMessage: {record.msg!r}\nArguments: {record.args!r}\n"))
    except Exception:  # reporting a logging problem must not cause another one
        pass


def _mask_all_handlers() -> None:
    """
    Mask keys in the finished text of every handler: ours, a library's own (pywebview
    adds one) and any added later. Only there is everything in one string: the message,
    its arguments and the traceback. A filter on a logger would miss its children's lines.
    """
    logging.Handler.format = _masked_format
    logging.Handler.handleError = _masked_handle_error


def configure_logging() -> None:
    _mask_all_handlers()
    settings = get_settings()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)

    os.makedirs(os.path.dirname(os.path.abspath(settings.log_file)), exist_ok=True)

    shared_processors = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.stdlib.add_logger_name,
    ]

    structlog.configure(
        processors=shared_processors
        + [
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            # plain: with rich installed, the default prints local variables, keys included
            structlog.dev.ConsoleRenderer(exception_formatter=structlog.dev.plain_traceback),
        ],
    )

    file_formatter = structlog.stdlib.ProcessorFormatter(
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.JSONRenderer(),
        ],
    )

    root = logging.getLogger()
    root.setLevel(level)

    # Console handler
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(formatter)
    root.addHandler(console)

    # File handler
    file_handler = logging.FileHandler(settings.log_file)
    file_handler.setFormatter(file_formatter)
    root.addHandler(file_handler)

    # Quiet noisy libraries, also with LOG_LEVEL=DEBUG. The HTTP ones log URLs and headers, and
    # hpack logs them encoded too, where a key can't be recognised (httpx2, httpcore2: anthropic's)
    for lib in ("httpx", "httpcore", "httpx2", "httpcore2", "hpack", "h2", "h11", "aiosqlite", "apscheduler"):
        logging.getLogger(lib).setLevel(logging.WARNING)


def get_logger(name: str) -> Any:
    return structlog.get_logger(name)
