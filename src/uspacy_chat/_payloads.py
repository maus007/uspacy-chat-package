"""Request-payload builders shared by the sync and async clients (no I/O here)."""

from __future__ import annotations

import uuid
from typing import Any, Iterable, Union

from .models import Chat

MuteUntil = Union[int, str]


def chat_items(body: Any) -> list[dict[str, Any]]:
    """GET /chats returns a bare list for INTERNAL chats but an envelope
    {"pinned": [...], "data": [...]} for EXTERNAL ones; pinned chats go first."""
    if isinstance(body, dict):
        return [*body.get("pinned", []), *body.get("data", [])]
    return body


def format_mention(user_id: int, name: str) -> str:
    """Inline mention markup for a message text; also put `user_id` in `mentioned`."""
    return f"{{@({user_id})[{name}]}}"


def mute_payload(chat_id: str, until: MuteUntil) -> dict[str, Any]:
    """`until` is a unix timestamp in milliseconds, or the string "forever"."""
    return {"id": chat_id, "muteUntil": until}


def members_payload(chat_id: str, member_ids: Iterable[int]) -> dict[str, Any]:
    return {"id": chat_id, "members": list(member_ids)}


def read_messages_payload(chat_id: str, message_ids: Iterable[str]) -> dict[str, Any]:
    return {"messagesIds": list(message_ids), "chatId": chat_id}


def update_chat_payload(
    chat: Chat,
    *,
    name: str | None = None,
    picture_url: str | None = None,
    anyone_can_change_members: bool | None = None,
) -> dict[str, Any]:
    """The web client sends the whole chat object back with the changed fields."""
    payload = dict(chat.raw)
    if name is not None:
        payload["name"] = name
    if picture_url is not None:
        payload["pictureUrl"] = picture_url
    if anyone_can_change_members is not None:
        payload["generalSettings"] = {
            **payload.get("generalSettings", {}),
            "anyoneCanChangeMembers": anyone_can_change_members,
        }
    return payload


def scheduled_message_payload(
    text: str,
    send_at: int,
    *,
    mentioned: list[Any] | None = None,
    attached_files: list[Any] | None = None,
    message_id: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": message_id or str(uuid.uuid4()),
        "message": text,
        "mentioned": mentioned or [],
        "sendAt": send_at,
    }
    if attached_files:
        payload["attachedFiles"] = attached_files
    return payload


def scheduled_message_update(
    *,
    text: str | None = None,
    send_at: int | None = None,
    mentioned: list[Any] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    if text is not None:
        payload["message"] = text
        payload["mentioned"] = mentioned or []
    elif mentioned is not None:
        payload["mentioned"] = mentioned
    if send_at is not None:
        payload["sendAt"] = send_at
    return payload


def quick_reply_payload(
    name: str,
    message: str,
    *,
    status: str = "active",
    type: str = "messenger",
    mail_theme: str = "",
    attachment_files: list[Any] | None = None,
) -> dict[str, Any]:
    return {
        "name": name,
        "message": message,
        "status": status,
        "mailTheme": mail_theme,
        "attachmentFiles": attachment_files or [],
        "type": type,
    }


def mention_group_payload(
    name: str,
    *,
    users: Iterable[int] = (),
    groups: Iterable[Any] = (),
    departments: Iterable[Any] = (),
) -> dict[str, Any]:
    return {
        "name": name,
        "users": list(users),
        "groups": list(groups),
        "departments": list(departments),
        "type": "custom",
    }
