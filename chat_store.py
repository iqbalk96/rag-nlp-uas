"""Penyimpanan riwayat percakapan di disk (chat_history.json) agar bertahan setelah halaman dimuat ulang."""
from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path

PATH = Path(os.environ.get("TANYAPASAL_HISTORY", Path(__file__).parent / "chat_history.json"))
TITLE_MAX = 40


def _load() -> dict:
    try:
        return json.loads(PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _save(data: dict) -> None:
    tmp = PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, PATH)  # tulis atomik: file tidak rusak jika proses terhenti


def list_chats() -> list[dict]:
    """Ringkasan percakapan, yang terbaru diperbarui di atas."""
    data = _load()
    items = [{"id": i, "title": c["title"], "updated": c["updated"]} for i, c in data.items()]
    return sorted(items, key=lambda c: c["updated"], reverse=True)


def get_title(chat_id: str) -> str:
    return _load().get(chat_id, {}).get("title", "")


def get_messages(chat_id: str) -> list[dict]:
    return _load().get(chat_id, {}).get("messages", [])


def new_chat(first_question: str) -> str:
    data = _load()
    cid = uuid.uuid4().hex[:12]
    title = " ".join(first_question.split())
    title = title if len(title) <= TITLE_MAX else title[: TITLE_MAX - 1].rstrip() + "…"
    now = time.time()
    data[cid] = {"title": title, "created": now, "updated": now, "messages": []}
    _save(data)
    return cid


def add_message(chat_id: str, role: str, text: str, hits: list | None = None,
                thinking: str = "") -> None:
    """hits: daftar (Chunk, skor); disimpan sebagai dict agar bisa di-JSON-kan."""
    data = _load()
    if chat_id not in data:
        return
    msg = {"role": role, "text": text}
    if thinking:
        msg["thinking"] = thinking
    if hits:
        msg["hits"] = [{"source": c.source, "page": c.page, "text": c.text, "score": s} for c, s in hits]
    data[chat_id]["messages"].append(msg)
    data[chat_id]["updated"] = time.time()
    _save(data)


def delete_chat(chat_id: str) -> None:
    data = _load()
    if data.pop(chat_id, None) is not None:
        _save(data)
