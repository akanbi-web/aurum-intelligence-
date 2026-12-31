from __future__ import annotations

import httpx

from app.config import settings


class TelegramNotificationError(RuntimeError):
    pass


def telegram_is_configured() -> bool:
    return bool(settings.telegram_bot_token and settings.telegram_chat_id)


def send_telegram_message(message: str) -> None:
    if not telegram_is_configured():
        raise TelegramNotificationError(
            "Telegram is not configured. Add TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in Render."
        )

    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
    try:
        response = httpx.post(
            url,
            json={
                "chat_id": settings.telegram_chat_id,
                "text": message,
                "disable_web_page_preview": True,
            },
            timeout=15.0,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or payload.get("ok") is not True:
            raise TelegramNotificationError("Telegram rejected the message.")
    except httpx.HTTPError as exc:
        raise TelegramNotificationError(
            "Could not reach Telegram. Check the bot token, chat ID and network."
        ) from exc
    except ValueError as exc:
        raise TelegramNotificationError("Telegram returned an unreadable response.") from exc
