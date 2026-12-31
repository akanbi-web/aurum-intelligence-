"""Scheduled AURUM signal evaluation and Telegram delivery."""
from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.analysis.donchian_v5 import (
    analyse_donchian,
    apply_next_m15_entry,
    closed_candles,
)
from app.config import settings
from app.notifications.telegram import (
    TelegramNotificationError,
    send_telegram_message,
    telegram_is_configured,
)
from app.providers.twelvedata import MarketDataError, TwelveDataProvider


def _signal_message(result: dict[str, Any], checked_at: datetime) -> str:
    risk = result["risk_template"]
    checklist = result["checklist"]
    return (
        "🟡 AURUM INTELLIGENCE — PAPER SIGNAL\n\n"
        f"Instrument: {settings.market_symbol}\n"
        f"Decision: {result['decision']}\n"
        f"Strategy: {result['strategy']}\n"
        f"Entry: {risk['entry']}\n"
        f"Stop loss: {risk['stop_loss']}\n"
        f"Take profit: {risk['take_profit']}\n"
        f"Reward:risk: 4:1\n"
        f"H4 trend: {checklist['h4_trend']['value']}\n"
        f"H1 ADX(14): {checklist['h1_adx14']['value']}\n"
        f"Signal close: {checklist['signal_session_utc']['close_time']}\n"
        f"Entry candle: {risk['entry_candle_time']}\n\n"
        "Research/paper-trading alert only. Verify the quote and spread in TradingView. "
        "No order has been placed.\n"
        f"Checked: {checked_at.isoformat()}"
    )


def _claim_signal(signal_id: str, state_path: str) -> bool:
    """Atomically claim a signal ID to prevent duplicate Telegram sends."""
    path = Path(state_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path, timeout=10) as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS sent_signals "
            "(signal_id TEXT PRIMARY KEY, sent_at TEXT NOT NULL)"
        )
        try:
            db.execute(
                "INSERT INTO sent_signals(signal_id, sent_at) VALUES (?, ?)",
                (signal_id, datetime.now(timezone.utc).isoformat()),
            )
            db.commit()
            return True
        except sqlite3.IntegrityError:
            return False


def evaluate_and_send_signal(
    *, now: datetime | None = None, state_path: str | None = None
) -> dict[str, Any]:
    """Evaluate the official setup and send at most one alert per signal ID."""
    checked_at = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    if not telegram_is_configured():
        raise TelegramNotificationError("Telegram credentials are not configured.")
    provider = TwelveDataProvider()
    h4_raw = provider.get_candles(interval="4h", outputsize=300)["candles"]
    h1_raw = provider.get_candles(interval="1h", outputsize=100)["candles"]
    m15_raw = provider.get_candles(interval="15min", outputsize=20)["candles"]
    m30_raw = provider.get_candles(interval="30min", outputsize=10)["candles"]
    h4 = closed_candles(h4_raw, timedelta(hours=4), checked_at)
    h1 = closed_candles(h1_raw, timedelta(hours=1), checked_at)
    m15 = closed_candles(m15_raw, timedelta(minutes=15), checked_at)
    m30 = closed_candles(m30_raw, timedelta(minutes=30), checked_at)
    result = analyse_donchian(h4, h1, m15, m30)
    result = apply_next_m15_entry(result, h1, m15_raw, checked_at)

    if result.get("status") != "ENTRY_CONFIRMED":
        return {
            "status": "no_alert",
            "decision": result.get("decision", "NO TRADE"),
            "reason": result.get("status", "NO_SETUP"),
            "checked_at": checked_at.isoformat(),
        }

    risk = result["risk_template"]
    identity = "|".join((
        settings.market_symbol,
        result["decision"],
        str(risk["entry_candle_time"]),
        str(risk["entry"]),
    ))
    signal_id = hashlib.sha256(identity.encode("utf-8")).hexdigest()
    path = state_path or getattr(settings, "signal_state_path", "/tmp/aurum_signal_state.sqlite3")
    if not _claim_signal(signal_id, path):
        return {"status": "duplicate_suppressed", "signal_id": signal_id}

    try:
        send_telegram_message(_signal_message(result, checked_at))
    except Exception:
        # Remove the claim if delivery failed so a later scheduled attempt can retry.
        with sqlite3.connect(path, timeout=10) as db:
            db.execute("DELETE FROM sent_signals WHERE signal_id = ?", (signal_id,))
            db.commit()
        raise
    return {
        "status": "sent",
        "decision": result["decision"],
        "signal_id": signal_id,
        "entry": risk["entry"],
        "stop_loss": risk["stop_loss"],
        "take_profit": risk["take_profit"],
    }
