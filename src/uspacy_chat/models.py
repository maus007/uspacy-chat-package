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
class Note:
    id: str
    chat_id: str
    text: str
    author_id: int
    created_at: int
    message_id: str = ""
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Note:
        return cls(
            id=d["id"],
            chat_id=d.get("chatId", ""),
            text=d.get("text", ""),
            author_id=d.get("authorId", 0),
            created_at=d.get("createdAt", 0),
            message_id=d.get("messageId", ""),
            raw=d,
        )


@dataclass
class ScheduledMessage:
    id: str
    chat_id: str
    message: str
    send_at: int
    status: str
    author_id: int = 0
    mentioned: list[Any] = field(default_factory=list)
    attached_files: list[Attachment] = field(default_factory=list)
    sent_message_id: str | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ScheduledMessage:
        return cls(
            id=d["id"],
            chat_id=d.get("chatId", ""),
            message=d.get("message", ""),
            send_at=d.get("sendAt", 0),
            status=d.get("status", ""),
            author_id=d.get("authorId", 0),
            mentioned=d.get("mentioned", []),
            attached_files=[Attachment.from_dict(a) for a in d.get("attachedFiles", [])],
            sent_message_id=d.get("sentMessageId"),
            raw=d,
        )


@dataclass
class QuickReply:
    id: str
    name: str
    message: str
    status: str
    type: str
    owner_id: int = 0
    created_at: int = 0
    updated_at: int = 0
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> QuickReply:
        return cls(
            id=d["id"],
            name=d.get("name", ""),
            message=d.get("message", ""),
            status=d.get("status", ""),
            type=d.get("type", ""),
            owner_id=d.get("ownerId", 0),
            created_at=d.get("createdAt", 0),
            updated_at=d.get("updatedAt", 0),
            raw=d,
        )


@dataclass
class MentionGroup:
    """A custom @-mention group ("Групи" in the mention picker)."""

    id: str
    name: str
    users: list[int] = field(default_factory=list)
    groups: list[Any] = field(default_factory=list)
    departments: list[Any] = field(default_factory=list)
    type: str = "custom"
    owner_id: int = 0
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> MentionGroup:
        return cls(
            id=d["id"],
            name=d.get("name", ""),
            users=d.get("users", []),
            groups=d.get("groups", []),
            departments=d.get("departments", []),
            type=d.get("type", "custom"),
            owner_id=d.get("ownerId", 0),
            raw=d,
        )


@dataclass
class UserSettings:
    auth_user_id: int
    internal_sound_enabled: bool
    external_sound_enabled: bool
    id: str = ""
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> UserSettings:
        return cls(
            auth_user_id=d.get("authUserId", 0),
            internal_sound_enabled=d.get("isInternalMsgSoundEnabled", False),
            external_sound_enabled=d.get("isExternalMsgSoundEnabled", False),
            id=d.get("id", ""),
            raw=d,
        )


@dataclass
class SearchResults:
    """Result of search_in_chat(): messages, files and links matched in one chat."""

    messages: list[Message] = field(default_factory=list)
    files: list[Any] = field(default_factory=list)
    links: list[Any] = field(default_factory=list)
    messages_total: int = 0
    files_total: int = 0
    links_total: int = 0
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> SearchResults:
        return cls(
            messages=[Message.from_dict(m) for m in d.get("messages", [])],
            files=d.get("files", []),
            links=d.get("links", []),
            messages_total=d.get("messagesMeta", {}).get("total", 0),
            files_total=d.get("filesMeta", {}).get("total", 0),
            links_total=d.get("linksMeta", {}).get("total", 0),
            raw=d,
        )


@dataclass
class User:
    """A company user (employee) from /company/v1/users. `auth_user_id` is the id
    used in Chat.members, Message.author_id and Message.mentioned."""

    id: int
    auth_user_id: int
    first_name: str
    last_name: str
    email: str
    active: bool = True
    is_app_bot: bool = False
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> User:
        emails = d.get("email") or []
        main_email = next((e.get("value", "") for e in emails if e.get("main")), "")
        if not main_email and emails:
            main_email = emails[0].get("value", "")
        return cls(
            id=d["id"],
            auth_user_id=d.get("authUserId", 0),
            first_name=d.get("firstName", ""),
            last_name=d.get("lastName", ""),
            email=main_email,
            active=d.get("active", True),
            is_app_bot=d.get("is_app_bot", False),
            raw=d,
        )


@dataclass
class Notification:
    """A notification from any uspacy service (tasks, crm, news_feed, activities,
    automations, ...). `data` is service-specific; see docs/API.md §16."""

    id: str
    recipient: int
    created_at: int
    topic: str
    type: str
    env: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    metadata: list[Any] = field(default_factory=list)
    read: bool = False
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Notification:
        return cls(
            id=d["id"],
            recipient=d.get("recipient", 0),
            created_at=d.get("createdAt", 0),
            topic=d.get("topic", ""),
            type=d.get("type", ""),
            env=d.get("env", ""),
            data=d.get("data", {}),
            metadata=d.get("metadata", []),
            read=d.get("read", False),
            raw=d,
        )

    @property
    def service(self) -> str:
        """Normalized originating service: "tasks", "crm", "newsfeed", "automations", ...
        (the raw value may carry a "-suffix", and the feed calls itself "news_feed")."""
        raw = self.data.get("service", "")
        return raw.split("-")[0].replace("news_feed", "newsfeed")

    @property
    def action(self) -> str:
        return self.data.get("action", "")

    @property
    def entity(self) -> dict[str, Any]:
        return self.data.get("entity") or {}

    @property
    def show(self) -> bool:
        """False for technical notifications the web client does not display."""
        return bool(self.data.get("show"))

    def mentions(self, user_id: int) -> bool:
        """True if this notification mentions the user (`user_id` is User.id, the
        internal id, as the web client's "Згадки" tab does)."""
        return user_id in (self.entity.get("mentioned") or {}).get("users", [])


@dataclass
class NotificationActionSetting:
    action: str
    value: bool


@dataclass
class NotificationEntitySetting:
    entity: str
    value: bool
    actions: list[NotificationActionSetting] = field(default_factory=list)


@dataclass
class NotificationSetting:
    """One cell of the notification-preferences matrix: a service delivered through
    one channel (`recipient_type`: portal | web | desktop | mobile | email)."""

    service: str
    recipient_type: str
    value: bool
    entities: list[NotificationEntitySetting] = field(default_factory=list)
    disabled: bool = False

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> NotificationSetting:
        return cls(
            service=d["service"],
            recipient_type=d["recipient_type"],
            value=d.get("value", False),
            disabled=d.get("disabled", False),
            entities=[
                NotificationEntitySetting(
                    entity=e["entity"],
                    value=e.get("value", False),
                    actions=[
                        NotificationActionSetting(a["action"], a.get("value", False))
                        for a in e.get("actions", [])
                    ],
                )
                for e in d.get("entities", [])
            ],
        )

    def to_payload(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "service": self.service,
            "recipient_type": self.recipient_type,
            "value": self.value,
            "entities": [
                {
                    "entity": e.entity,
                    "value": e.value,
                    "actions": [{"action": a.action, "value": a.value} for a in e.actions],
                }
                for e in self.entities
            ],
        }
        if self.disabled:
            payload["disabled"] = True
        return payload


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
    assigned: bool = False
    general_settings: dict[str, Any] = field(default_factory=dict)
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
            assigned=d.get("assigned", False),
            general_settings=d.get("generalSettings", {}),
            raw=d,
        )
