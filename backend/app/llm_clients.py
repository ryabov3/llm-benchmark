from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx
from gigachat import GigaChat
from gigachat.models import Chat, Messages, MessagesRole

from .config import AVAILABLE_MODELS, SYSTEM_PROMPT, settings
from .schemas import AttachedFileContext, ChatMessage, ChatResponse


def get_model_config(model_id: str) -> dict[str, Any]:
    for item in AVAILABLE_MODELS:
        if item["id"] == model_id:
            return item
    raise ValueError(f"Неизвестная модель: {model_id}")


def build_messages_payload(
    messages: list[ChatMessage],
    files: list[AttachedFileContext],
) -> list[dict[str, str]]:
    system_text = SYSTEM_PROMPT
    if files:
        file_blocks = []
        for f in files:
            file_blocks.append(
                f"=== ЗАГРУЖЕННЫЙ ФАЙЛ: {f.filename} ===\n{f.content}\n=== КОНЕЦ ФАЙЛА: {f.filename} ==="
            )
        system_text = (
            f"{SYSTEM_PROMPT}\n\n"
            "Сотрудник прикрепил к диалогу следующие документы. Обязательно опирайся на них, "
            "сохраняй точные числовые параметры и не искажай требования:\n\n"
            + "\n\n".join(file_blocks)
        )

    payload = [{"role": "system", "content": system_text}]
    for msg in messages:
        payload.append({"role": msg.role, "content": msg.content})
    return payload


async def list_ollama_installed_tags() -> tuple[bool, set[str]]:
    url = f"{settings.ollama_base_url.rstrip('/')}/api/tags"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            data = resp.json()
            tags: set[str] = set()
            for model in data.get("models", []):
                name = model.get("name", "")
                if name:
                    tags.add(name)
                    if name.endswith(":latest"):
                        tags.add(name[: -len(":latest")])
            return True, tags
    except Exception:
        return False, set()


async def pull_ollama_model(model_tag: str) -> dict[str, Any]:
    url = f"{settings.ollama_base_url.rstrip('/')}/api/pull"
    async with httpx.AsyncClient(timeout=900.0) as client:
        resp = await client.post(url, json={"name": model_tag, "stream": False})
        resp.raise_for_status()
        return resp.json()


async def _call_ollama(
    model_cfg: dict[str, Any],
    payload_messages: list[dict[str, str]],
    temperature: float,
) -> ChatResponse:
    url = f"{settings.ollama_base_url.rstrip('/')}/api/chat"
    request_body: dict[str, Any] = {
        "model": model_cfg["model_tag"],
        "messages": payload_messages,
        "stream": False,
        "options": {
            "temperature": temperature,
            "num_ctx": 16384,
            "num_gpu": 99,
        },
    }
    if model_cfg["model_tag"].startswith("qwen3"):
        request_body["think"] = False

    started = time.perf_counter()
    async with httpx.AsyncClient(timeout=300.0) as client:
        resp = await client.post(url, json=request_body)
        if resp.status_code == 404:
            raise RuntimeError(
                f"Модель '{model_cfg['model_tag']}' ещё не загружена в Ollama. "
                "Нажмите «Скачать» в интерфейсе или дождитесь завершения контейнера ollama-pull."
            )
        if resp.status_code >= 400:
            try:
                err_detail = resp.json().get("error") or resp.text
            except Exception:
                err_detail = resp.text
            raise RuntimeError(
                f"Ошибка Ollama ({resp.status_code}) для модели {model_cfg['model_tag']}: {err_detail}"
            )
        data = resp.json()

    elapsed = round(time.perf_counter() - started, 2)
    msg_obj = data.get("message", {}) or {}
    reply_text = (msg_obj.get("content") or "").strip()
    if not reply_text and msg_obj.get("thinking"):
        reply_text = msg_obj["thinking"].strip()
    if not reply_text:
        raise RuntimeError(
            f"Модель {model_cfg['model_tag']} вернула пустой ответ. Попробуйте сократить объём прикреплённых файлов или повторить запрос."
        )

    return ChatResponse(
        model_id=model_cfg["id"],
        model_tag=model_cfg["model_tag"],
        provider="ollama",
        reply=reply_text,
        latency_sec=elapsed,
        prompt_tokens=data.get("prompt_eval_count"),
        completion_tokens=data.get("eval_count"),
    )


def _call_gigachat_sync(
    model_cfg: dict[str, Any],
    payload_messages: list[dict[str, str]],
    temperature: float,
) -> ChatResponse:
    if not settings.gigachat_credentials:
        raise RuntimeError(
            "Не задан GIGACHAT_CREDENTIALS в .env для подключения к GigaChat API."
        )

    role_map = {
        "system": MessagesRole.SYSTEM,
        "user": MessagesRole.USER,
        "assistant": MessagesRole.ASSISTANT,
    }
    gc_messages = [
        Messages(role=role_map[m["role"]], content=m["content"])
        for m in payload_messages
    ]

    model_name = settings.gigachat_model or model_cfg["model_tag"]
    started = time.perf_counter()
    with GigaChat(
        credentials=settings.gigachat_credentials,
        scope=settings.gigachat_scope,
        model=model_name,
        verify_ssl_certs=settings.gigachat_verify_ssl_certs,
    ) as giga:
        chat_payload = Chat(
            model=model_name,
            messages=gc_messages,
            temperature=temperature,
        )
        response = giga.chat(chat_payload)

    elapsed = round(time.perf_counter() - started, 2)
    reply_text = response.choices[0].message.content.strip()
    usage = getattr(response, "usage", None)
    return ChatResponse(
        model_id=model_cfg["id"],
        model_tag=model_name,
        provider="gigachat",
        reply=reply_text,
        latency_sec=elapsed,
        prompt_tokens=getattr(usage, "prompt_tokens", None) if usage else None,
        completion_tokens=getattr(usage, "completion_tokens", None) if usage else None,
    )


async def generate_chat_reply(
    model_id: str,
    messages: list[ChatMessage],
    files: list[AttachedFileContext],
    temperature: float | None = None,
) -> ChatResponse:
    model_cfg = get_model_config(model_id)
    temp = settings.default_temperature if temperature is None else temperature
    payload_messages = build_messages_payload(messages, files)

    if model_cfg["provider"] == "ollama":
        return await _call_ollama(model_cfg, payload_messages, temp)
    if model_cfg["provider"] == "gigachat":
        return await asyncio.to_thread(
            _call_gigachat_sync, model_cfg, payload_messages, temp
        )
    raise ValueError(f"Неподдерживаемый провайдер: {model_cfg['provider']}")
