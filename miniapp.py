"""Telegram Mini App HTTP endpoints for Weffy AI (stdlib only)."""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl

log = logging.getLogger("weffy-miniapp")
DAILY_LIMIT = max(1, int(os.getenv("MINIAPP_DAILY_LIMIT", "10")))
MAX_AGE_SECONDS = 24 * 60 * 60
MAX_BODY = 16_000

MODELS_BY_LEVEL = {
    "economy": ["@cf/meta/llama-3.1-8b-instruct-fp8-fast", "@cf/zai-org/glm-4.7-flash", "@cf/google/gemma-4-26b-a4b-it"],
    "normal": ["@cf/google/gemma-4-26b-a4b-it", "@cf/qwen/qwen3.8-27b", "@cf/zai-org/glm-5.3"],
    "maximum": ["@cf/deepseek-ai/deepseek-v4.1-flash-1017", "@cf/meta/llama-3.3-70b-instruct-fp8-fast", "@cf/openai/gpt-oss-20b", "@cf/zai-org/glm-5.3"],
}
LEVEL_LABELS = {"economy": "Эконом", "normal": "Нормал", "maximum": "Максимум"}


def _json(handler, status: int, payload: dict) -> None:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)


def _read_json(handler) -> dict:
    length = int(handler.headers.get("Content-Length", "0"))
    if length < 0 or length > MAX_BODY:
        raise ValueError("Слишком большой запрос")
    raw = handler.rfile.read(length)
    return json.loads(raw.decode("utf-8") or "{}")


def _telegram_user(init_data: str) -> dict:
    from bot import BOT_TOKEN
    if not BOT_TOKEN:
        raise ValueError("Telegram bot token is not configured")
    pairs = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=False))
    received_hash = pairs.pop("hash", "")
    if not received_hash:
        raise ValueError("Нет подписи Telegram")
    auth_date = int(pairs.get("auth_date", "0"))
    now = int(time.time())
    if auth_date > now + 60 or now - auth_date > MAX_AGE_SECONDS:
        raise ValueError("Данные авторизации Telegram устарели")
    data_check_string = "\n".join(f"{key}={value}" for key, value in sorted(pairs.items()))
    secret_key = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
    expected_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_hash, received_hash):
        raise ValueError("Неверная подпись Telegram")
    user = json.loads(pairs.get("user", "{}"))
    if not isinstance(user, dict) or not user.get("id"):
        raise ValueError("Telegram не передал пользователя")
    return user


def _authenticate(handler) -> dict:
    init_data = handler.headers.get("X-Telegram-Init-Data", "")
    if not init_data:
        raise ValueError("Открой Mini App через Telegram")
    return _telegram_user(init_data)


def _usage(user_id: int, level: str = "normal") -> dict:
    from bot import memory_db
    if memory_db is None:
        return {"used": 0, "limit": DAILY_LIMIT, "remaining": DAILY_LIMIT, "memory_enabled": False, "level": level}
    today = datetime.now(timezone.utc).date().isoformat()
    result = (
        memory_db.table("weffy_usage")
        .select("requests_used")
        .eq("telegram_user_id", user_id)
        .eq("usage_date", today)
        .eq("mode", level)
        .limit(1)
        .execute()
    )
    used = int(result.data[0]["requests_used"]) if result.data else 0
    return {"used": used, "limit": DAILY_LIMIT, "remaining": max(0, DAILY_LIMIT-used), "memory_enabled": True, "level": level}


def _consume(user_id: int, level: str) -> dict:
    from bot import memory_db
    if memory_db is None:
        raise RuntimeError("Постоянная память и лимиты не настроены: добавь Supabase в Render и выполни supabase/miniapp.sql")
    result = memory_db.rpc("weffy_consume_quota", {
        "p_telegram_user_id": user_id,
        "p_daily_limit": DAILY_LIMIT,
        "p_mode": level,
    }).execute()
    row = result.data[0] if isinstance(result.data, list) and result.data else result.data
    if not row:
        raise RuntimeError("Не удалось получить дневной лимит")
    return {
        "allowed": bool(row.get("allowed")),
        "used": int(row.get("used", 0)),
        "limit": int(row.get("daily_limit", DAILY_LIMIT)),
        "remaining": max(0, int(row.get("daily_limit", DAILY_LIMIT))-int(row.get("used", 0))),
        "level": level,
    }


def handle_miniapp_request(handler) -> bool:
    path = handler.path.split("?", 1)[0]
    if handler.command == "GET" and path in ("/app", "/app/"):
        html = (Path(__file__).parent / "docs" / "index.html").read_bytes()
        handler.send_response(200)
        handler.send_header("Content-Type", "text/html; charset=utf-8")
        handler.send_header("Cache-Control", "no-cache")
        handler.send_header("Content-Length", str(len(html)))
        handler.end_headers()
        handler.wfile.write(html)
        return True

    if path not in ("/api/auth", "/api/chat", "/api/usage"):
        return False

    if handler.command == "GET" and path == "/api/usage":
        try:
            user = _authenticate(handler)
            from bot import memory_db
            if memory_db is None:
                return _json(handler, 503, {"error": "Supabase ещё не подключён"} ) or True
            return _json(handler, 200, _usage(int(user["id"]))) or True
        except Exception as exc:
            return _json(handler, 401, {"error": str(exc)}) or True

    if handler.command != "POST":
        _json(handler, 405, {"error": "Method not allowed"})
        return True

    try:
        payload = _read_json(handler)
        user = _authenticate(handler) if path == "/api/chat" else _telegram_user(str(payload.get("initData", "")))
        user_id = int(user["id"])
        if path == "/api/auth":
            from bot import memory_db
            usage = _usage(user_id, "normal") if memory_db is not None else {
                "used": 0, "limit": DAILY_LIMIT, "remaining": DAILY_LIMIT, "memory_enabled": False, "level": "normal"
            }
            usage_by_level = {level: (_usage(user_id, level) if memory_db is not None else {**usage, "level": level}) for level in LEVEL_LABELS}
            return _json(handler, 200, {
                "user": {
                    "id": user_id,
                    "first_name": str(user.get("first_name", "Пользователь"))[:64],
                    "username": str(user.get("username", ""))[:64],
                    "photo_url": str(user.get("photo_url", ""))[:1000],
                },
                "levels": [{"id": key, "label": value} for key, value in LEVEL_LABELS.items()],
                "usage": usage,
                "usage_by_level": usage_by_level,
            }) or True

        query = str(payload.get("message", "")).strip()
        level = str(payload.get("level", "normal"))
        if not query or len(query) > 4000:
            return _json(handler, 400, {"error": "Сообщение должно содержать от 1 до 4000 символов"}) or True
        if level not in MODELS_BY_LEVEL:
            return _json(handler, 400, {"error": "Выбран неизвестный режим сложности"}) or True

        from bot import (
            query_is_blocked, load_user_memory, save_memory_turn,
            generate_answer, search_web, memory_db,
        )
        if memory_db is None:
            return _json(handler, 503, {"error": "Память и лимиты не подключены. Настрой Supabase."}) or True
        if query_is_blocked(query):
            return _json(handler, 400, {"error": "Запрос отклонён фильтром ограничений"}) or True

        quota = _consume(user_id, level)
        if not quota["allowed"]:
            return _json(handler, 429, {
                "error": "Дневной лимит исчерпан", "usage": quota
            }) or True

        results = []
        if not re.fullmatch(r"[\s!?.:,;…]*(?:привет|здравствуй(?:те)?|хай|hello|hi|спасибо|ок|окей)[\s!?.:,;…]*", query, re.IGNORECASE):
            try:
                results = search_web(query)
            except Exception as exc:
                log.warning("Mini App search failed: %s", type(exc).__name__)
        history = load_user_memory(user_id)
        answer = generate_answer(query, results, history, model_override=MODELS_BY_LEVEL[level][0])
        save_memory_turn(user_id, query, answer)
        return _json(handler, 200, {
            "answer": answer,
            "level": level,
            "usage": {**quota, "used": quota["used"], "remaining": quota["remaining"]},
        }) or True
    except ValueError as exc:
        return _json(handler, 401, {"error": str(exc)}) or True
    except Exception as exc:
        log.exception("Mini App request failed")
        return _json(handler, 500, {"error": "Ошибка сервера. Проверь Supabase и AI endpoint."}) or True
