from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class CurrentUser:
    id: int
    auth_user_id: int
    email: str
    first_name: str
    last_name: str
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> CurrentUser:
        emails = d.get("email") or []
        main_email = next((e.get("value", "") for e in emails if e.get("main")), "")
        if not main_email and emails:
            main_email = emails[0].get("value", "")
        return cls(
            id=d["id"],
            auth_user_id=d.get("authUserId", 0),
            email=main_email,
            first_name=d.get("firstName", ""),
            last_name=d.get("lastName", ""),
            raw=d,
        )


@dataclass
class Attachment:
    id: int
    entity_type: str
    entity_id: str
    upload_id: str
    original_filename: str
    size: int
    url: str
    width: int | None = None
    height: int | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Attachment:
        return cls(
            id=d["id"],
            entity_type=d.get("entityType", ""),
            entity_id=d.get("entityId", ""),
            upload_id=d.get("uploadId", ""),
            original_filename=d.get("originalFilename", ""),
            size=d.get("size", 0),
            url=d.get("url", ""),
            width=d.get("width"),
            height=d.get("height"),
            raw=d,
        )

    def to_payload(self) -> dict[str, Any]:
        return self.raw


@dataclass
class ForwardRef:
    chat_id: str
    author_id: int
    message_id: str

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ForwardRef:
        return cls(
            chat_id=d.get("chatId", ""),
            author_id=d.get("authorId", 0),
            message_id=d.get("messageId", ""),
        )


@dataclass
class Message:
    id: str
    chat_id: str
    author_id: int
    message: str
    type: str
    timestamp: int
    read_by: list[int] = field(default_factory=list)
    attached_files: list[Attachment] = field(default_factory=list)
    mentioned: list[Any] = field(default_factory=list)
    relations: list[Any] = field(default_factory=list)
    parent_message: Message | None = None
    forwarded_from: ForwardRef | None = None
    update_timestamp: int | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Message:
        parent_message = d.get("parentMessage")
        ref = d.get("ref")
        return cls(
            id=d["id"],
            chat_id=d.get("chatId", ""),
            author_id=d.get("authorId", 0),
            message=d.get("message", ""),
            type=d.get("type", "MESSAGE"),
            timestamp=d.get("timestamp", 0),
            read_by=d.get("readBy", []),
            attached_files=[Attachment.from_dict(a) for a in d.get("attachedFiles", [])],
            mentioned=d.get("mentioned", []),
            relations=d.get("relations", []),
            parent_message=Message.from_dict(parent_message)
            if isinstance(parent_message, dict)
            else None,
            forwarded_from=ForwardRef.from_dict(ref) if ref else None,
            update_timestamp=d.get("updateTimestamp"),
            raw=d,
        )


@dataclass
class Chat:
    id: str
    name: str
    type: str
    members: list[int] = field(default_factory=list)
    owner_id: int = 0
    active: bool = True
    pinned: bool = False
    unread_count: int = 0
    created_at: int = 0
    last_message: Message | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Chat:
        last_message = d.get("lastMessage")
        return cls(
            id=d["id"],
            name=d.get("name", ""),
            type=d.get("type", ""),
            members=d.get("members", []),
            owner_id=d.get("ownerId", 0),
            active=d.get("active", True),
            pinned=d.get("pinned", False),
            unread_count=d.get("unreadCount", 0),
            created_at=d.get("createdAt", 0),
            last_message=Message.from_dict(last_message) if last_message else None,
            raw=d,
        )
