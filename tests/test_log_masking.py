"""Keys stay out of engine.log, the console, and the errors stored for the Activity screen."""
from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
import respx
from click.testing import CliRunner

REPO_ROOT = Path(__file__).resolve().parent.parent

# Made up, in the shape of the real ones
FAKE_KEYS = {
    "TELEGRAM_BOT_TOKEN": "987654321:FAKE_telegram-token_for_tests_000000",
    "ANTHROPIC_API_KEY": "sk-ant-FAKE-anthropic-key-for-tests",
    "TRAVELPAYOUTS_TOKEN": "FAKEtravelpayoutstokenfortests00",
    "EXCHANGE_RATE_API_KEY": "FAKEexchangeratekey00000",
}
NEW_TOKEN = "123123123:FAKE_token_saved_while_running_00000"
STRANGER_TOKEN = "555555555:FAKE_token_that_is_not_configured_0"
STRANGER_KEY = "FAKEkeynotconfigured0000"
ANSWERS = {
    "502": {"return_value": httpx.Response(502)},
    "403": {"return_value": httpx.Response(403)},
    "timeout": {"side_effect": httpx.ReadTimeout("timed out")},
}


# ── Run in a child process (it needs its own logging): one Python call each ───

def _start_logging() -> None:
    from utils.logging_config import configure_logging

    configure_logging()


def child_failed_requests() -> None:
    """The real call sites, each answered with a 502, a 403 and a timeout."""
    from normalizers.currency import CurrencyConverter
    from notifier import telegram
    from notifier.commands import CommandBot
    from storage.database import init_db
    from utils.doctor import check_telegram

    async def no_pause(seconds: float) -> None:
        pass

    async def main() -> None:
        await init_db()
        for answer in ANSWERS.values():
            with respx.mock(assert_all_called=False) as router:
                router.route(host="api.telegram.org").mock(**answer)
                router.route(host="v6.exchangerate-api.com").mock(**answer)
                notifier = telegram.TelegramNotifier()
                stop = asyncio.Event()
                bot = asyncio.create_task(CommandBot(notifier).run(stop))
                while not any(c.request.url.path.endswith("/getUpdates") for c in router.calls):
                    await asyncio.sleep(0.01)
                stop.set()
                await bot
                await CurrencyConverter().fetch_live_rates()
                await notifier.deliver("hello")
                for check in await check_telegram():
                    print(check.line())

    _start_logging()
    telegram._pause = no_pause
    asyncio.run(main())


def child_every_way_to_log() -> None:
    """Tracebacks, arguments, stack, extras, URL-encoded keys, other loggers and handlers, a new key, bad lines."""
    from urllib.parse import quote

    from config import get_settings
    from utils.logging_config import get_logger

    _start_logging()
    # A library with a handler of its own, as pywebview has
    library = logging.getLogger("a_library.child")
    library.addHandler(logging.StreamHandler())
    get_settings()

    def log_all(name: str, key: str) -> None:
        url = f"https://api.telegram.org/bot{key}/getMe"
        try:
            try:
                httpx.Response(502, request=httpx.Request("GET", url)).raise_for_status()
            except httpx.HTTPStatusError as exc:
                raise RuntimeError(f"wrapped {key}") from exc
        except RuntimeError as exc:
            get_logger("app").error(f"{name}_structured", error=str(exc), nested={"keys": [key]}, exc_info=True)
            library.exception("%s_library %s", name, exc)
            library.warning("%s_bad_line %d", name, key)  # logging reports it, with the error above as context
        library.warning("%s_arguments %s %r", name, key, {"key": key.encode()}, stack_info=True, extra={"key": key})
        library.warning("%s_encoded https://example.com/?key=%s", name, quote(key, safe=""))

    for name, key in FAKE_KEYS.items():
        log_all(name, key)
    os.environ["TELEGRAM_BOT_TOKEN"] = NEW_TOKEN  # what saving a key in Settings does
    get_settings.cache_clear()
    get_settings()
    log_all("saved_later", NEW_TOKEN)
    log_all("replaced", FAKE_KEYS["TELEGRAM_BOT_TOKEN"])


def child_http2_headers() -> None:
    import hpack

    _start_logging()
    hpack.Encoder().encode([(b"x-access-token", FAKE_KEYS["TRAVELPAYOUTS_TOKEN"].encode())])
    logging.getLogger("h2.connection").debug("Send headers %s", FAKE_KEYS["TRAVELPAYOUTS_TOKEN"])
    logging.getLogger("app").warning("http2_done")


def _run_child(function: str, level: str, folder: Path) -> tuple[str, str]:
    """(engine.log, console output) of a child function run in its own process."""
    log_file = folder / "engine.log"
    env = dict(os.environ, **FAKE_KEYS, TELEGRAM_CHAT_ID="4242", LOG_LEVEL=level, LOG_FILE=str(log_file),
               DATABASE_URL=f"sqlite+aiosqlite:///{folder / 'child.db'}", PYTHONPATH=str(REPO_ROOT),
               PYTHONIOENCODING="utf-8")
    proc = subprocess.run(
        [sys.executable, "-c", f"from tests import test_log_masking as t; t.{function}()"],
        cwd=folder, env=env, capture_output=True, text=True, encoding="utf-8", timeout=120,
    )
    assert proc.returncode == 0, "the child process failed"  # its output may hold the fake keys
    return log_file.read_text(encoding="utf-8", errors="replace"), proc.stdout + proc.stderr


def _leaks(text: str) -> list[str]:
    """Which fake keys the text holds; the part after a token's colon is enough."""
    keys = {**FAKE_KEYS, "NEW_TOKEN": NEW_TOKEN}
    return [name for name, key in keys.items() if key.split(":")[-1].lower() in text.lower()]


@pytest.mark.parametrize("level", ["INFO", "DEBUG"])
def test_failed_requests_leave_no_key_in_the_log(tmp_path, level):
    log, console = _run_child("child_failed_requests", level, tmp_path)

    assert _leaks(log) == [] and _leaks(console) == []
    for event in ("telegram_commands_poll_failed", "currency_fetch_failed"):
        lines = [line for line in log.splitlines() if event in line]
        assert len(lines) == len(ANSWERS)
        assert "HTTPStatusError (HTTP 502)" in lines[0] and "HTTPStatusError (HTTP 403)" in lines[1]
        assert "ReadTimeout" in lines[2]
    assert "telegram_send_error" in log and "could not reach Telegram" in console


@pytest.mark.parametrize("level", ["INFO", "DEBUG"])
def test_no_way_of_logging_leaks_a_key(tmp_path, level):
    log, console = _run_child("child_every_way_to_log", level, tmp_path)

    assert _leaks(log) == [] and _leaks(console) == []
    for name in (*FAKE_KEYS, "saved_later", "replaced"):
        for kind in ("structured", "library", "arguments", "encoded"):
            assert f"{name}_{kind}" in log and f"{name}_{kind}" in console
        assert f"Arguments: ('{name}', '***')" in console  # logging's own report of a line it couldn't write
    assert "Traceback" in console and "/bot***/getMe" in console


@pytest.mark.parametrize("level", ["INFO", "DEBUG"])
def test_http2_headers_are_not_logged(tmp_path, level):
    log, console = _run_child("child_http2_headers", level, tmp_path)

    assert "http2_done" in log
    for text in (log, console):
        # hpack also logs the header block encoded, where a key can't be recognised
        assert _leaks(text) == [] and "Encoded header block" not in text


# ── Masking ───────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("url", [
    f"https://api.telegram.org/bot{STRANGER_TOKEN}/getUpdates?offset=1",
    f"https://api.telegram.org/bot{STRANGER_TOKEN.replace(':', '%3A')}/getMe",
    f"/bot{STRANGER_TOKEN}/sendMessage",
    f"token={STRANGER_TOKEN}",
    f"https://v6.exchangerate-api.com/v6/{STRANGER_KEY}/latest/EUR",
])
def test_keys_that_are_not_configured_are_masked_by_their_place(url):
    from utils.masking import mask_secrets

    masked = mask_secrets(f"Client error for url '{url}'")

    assert STRANGER_TOKEN.split(":")[1] not in masked and STRANGER_KEY not in masked and "***" in masked


def test_short_and_empty_values_and_ordinary_text_are_left_alone():
    from config import Settings
    from utils.masking import mask_secrets

    Settings(_env_file=None, telegram_bot_token="", travelpayouts_token="   ", anthropic_api_key="a",
             exchange_rate_api_key="error")
    text = "2026-12-29T10:11:12 error at https://example.com/bottom/42 a:b api /robots.txt"

    assert mask_secrets(text) == text


def test_every_key_setting_is_masked():
    from config import SECRET_SUFFIXES, Settings

    # A new setting that holds a key must end like one of these to be masked
    assert {name.upper() for name in Settings.model_fields if name.endswith(SECRET_SUFFIXES)} == set(FAKE_KEYS)


async def test_errors_stored_for_the_activity_screen_hold_no_key(engine, monkeypatch):
    from config import get_settings
    from scrapers.base import BaseFlightScraper

    monkeypatch.setenv("TRAVELPAYOUTS_TOKEN", FAKE_KEYS["TRAVELPAYOUTS_TOKEN"])
    get_settings.cache_clear()
    get_settings()

    class Failing(BaseFlightScraper):
        source_id = "failing"
        raises = False

        async def scrape(self, tasks):
            message = f"Illegal header value b'{FAKE_KEYS['TRAVELPAYOUTS_TOKEN']}'"
            if self.raises:
                raise RuntimeError(message)
            self._record_error(message)
            return []

    scraper = Failing()
    assert (await scraper.safe_scrape([])).error == "Illegal header value b'***'"
    scraper.raises = True
    assert (await scraper.safe_scrape([])).error == "Illegal header value b'***'"


def test_the_command_line_masks_too(engine):
    from main import cli

    CliRunner().invoke(cli, ["healthcheck"])  # any command: they all configure logging
    record = logging.LogRecord("x", logging.INFO, __file__, 1, f"/bot{STRANGER_TOKEN}/getMe", None, None)

    assert logging.StreamHandler().format(record) == "/bot***/getMe"
