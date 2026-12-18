"""Request-payload builders shared by the sync and async clients (no I/O here)."""

from __future__ import annotations

import uuid
from typing import Any, Iterable, Union
from urllib.parse import urlsplit, urlunsplit

from .models import Chat, Notification, NotificationSetting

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


def notifications_socket_url(base_url: str) -> str:
    """The notifications Socket.IO host is the portal host with its first label
    replaced by "sns": https://stage5.staging.uspacy.tech -> https://sns.staging.uspacy.tech,
    https://acme.uspacy.eu -> https://sns.uspacy.eu."""
    parts = urlsplit(base_url)
    host = (parts.hostname or "").split(".", 1)
    sns_host = f"sns.{host[1]}" if len(host) == 2 else f"sns.{host[0]}"
    netloc = sns_host + (f":{parts.port}" if parts.port else "")
    return urlunsplit((parts.scheme, netloc, "", "", ""))


def mark_read_payload(notifications: Iterable[Notification]) -> dict[str, Any]:
    """`filter` (required, non-empty) lists the notifications by `createdAt`. For a
    single notification the web client also sends its id, used for the realtime echo."""
    items = list(notifications)
    payload: dict[str, Any] = {"filter": [{"createdAt": n.created_at} for n in items]}
    if len(items) == 1:
        payload["notificationId"] = items[0].id
    return payload


def apply_notification_setting(
    settings: Iterable[NotificationSetting],
    service: str,
    recipient_type: str,
    enabled: bool,
    *,
    entity: str | None = None,
    action: str | None = None,
) -> list[NotificationSetting]:
    """Return the settings cells that change when one flag is set. Sets exactly the
    targeted flag: the whole cell (no entity), an entity, or one action of an entity."""
    if action is not None and entity is None:
        raise ValueError("action requires entity")
    changed: list[NotificationSetting] = []
    for cell in settings:
        if cell.service != service or cell.recipient_type != recipient_type:
            continue
        if entity is None:
            cell.value = enabled
        else:
            matches = [e for e in cell.entities if e.entity == entity]
            if not matches:
                raise ValueError(f"no entity {entity!r} in {service}/{recipient_type}")
            for e in matches:
                if action is None:
                    e.value = enabled
                else:
                    acts = [a for a in e.actions if a.action == action]
                    if not acts:
                        raise ValueError(f"no action {action!r} in entity {entity!r}")
                    for a in acts:
                        a.value = enabled
        changed.append(cell)
    if not changed:
        raise ValueError(f"no setting for {service}/{recipient_type}")
    return changed
