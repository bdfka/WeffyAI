"""Telegram API heartbeat for Weffy AI.

Checks the configured bot token every 3 minutes. This verifies that Telegram's
Bot API is reachable and the token is valid; it does NOT keep a hosting
provider's sleeping service awake or restart bot.py.
"""
import json
import logging
import os
import time
from urllib.error import URLError
from urllib.request import urlopen

from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
INTERVAL_SECONDS = 180
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s %(levelname)s %(message)s",
)
logger = logging.getLogger("weffy-keepalive")


def check_bot() -> bool:
    if not TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN is not set")
        return False

    url = f"https://api.telegram.org/bot{TOKEN}/getMe"
    try:
        with urlopen(url, timeout=15) as response:
            payload = json.loads(response.read().decode("utf-8"))
        if payload.get("ok"):
            bot = payload.get("result", {})
            logger.info("Telegram API OK — @%s", bot.get("username", "unknown"))
            return True
        logger.error("Telegram API returned an error: %s", payload.get("description"))
    except (URLError, TimeoutError, ValueError) as exc:
        logger.warning("Heartbeat failed: %s", exc)
    return False


def main() -> None:
    logger.info("Weffy AI heartbeat started; interval: %s seconds", INTERVAL_SECONDS)
    while True:
        check_bot()
        time.sleep(INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
