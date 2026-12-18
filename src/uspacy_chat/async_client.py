from __future__ import annotations

import inspect
import os
import time
import uuid
from typing import Any, Awaitable, Callable, Iterable

import httpx
import socketio

from ._grpcweb import (
    Reaction,
    decode_reactions_response,
    encode_add_reaction_request,
    encode_delete_reaction_request,
    encode_get_entities_reactions_request,
)
from ._jwt import decode_jwt_claims
from ._payloads import (
    MuteUntil,
    apply_notification_setting,
    chat_items,
    mark_read_payload,
    members_payload,
    mention_group_payload,
    mute_payload,
    notifications_socket_url,
    quick_reply_payload,
    read_messages_payload,
    scheduled_message_payload,
    scheduled_message_update,
    update_chat_payload,
)
from .exceptions import ApiError, AuthError
from .models import (
    Attachment,
    Chat,
    CurrentUser,
    MentionGroup,
    Message,
    Note,
    Notification,
    NotificationSetting,
    QuickReply,
    ScheduledMessage,
    SearchResults,
    User,
    UserSettings,
)


class AsyncUspacyChatClient:
    """Async client for the uspacy chat (REST + Socket.IO realtime)."""

    def __init__(
        self,
        base_url: str,
        jwt: str | None = None,
        timeout: float = 15.0,
        socketio_path: str = "messenger-websocket",
        notifications_url: str | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.notifications_url = notifications_url or notifications_socket_url(self.base_url)
        self.jwt = jwt
        self.refresh_token: str | None = None
        self.socketio_path = socketio_path
        self._http = httpx.AsyncClient(timeout=timeout)
        self._sio = socketio.AsyncClient()
        self._notif_sio = socketio.AsyncClient()

    async def aclose(self) -> None:
        await self._http.aclose()
        if self._sio.connected:
            await self._sio.disconnect()
        if self._notif_sio.connected:
            await self._notif_sio.disconnect()

    # --- auth ---
    async def login(self, email: str, password: str) -> str:
        resp = await self._http.post(
            f"{self.base_url}/auth/v1/auth/sign_in/",
            json={"email": email, "password": password},
        )
        self._raise_for_status(resp)
        data = resp.json()
        self.jwt = data["jwt"]
        self.refresh_token = data.get("refreshToken")
        return self.jwt

    def _auth_headers(self) -> dict[str, str]:
        if not self.jwt:
            raise AuthError("Not authenticated: call login() or pass jwt=")
        return {"Authorization": f"Bearer {self.jwt}"}

    def _raise_for_status(self, resp: httpx.Response) -> None:
        if resp.status_code == 401:
            raise AuthError(f"Authentication failed: {resp.text}")
        if not resp.is_success:
            raise ApiError(resp.status_code, resp.text)

    async def get_current_user(self) -> CurrentUser:
        """Profile of the authenticated user, including both id namespaces:
        CurrentUser.id (used by reactions) and CurrentUser.auth_user_id (used as
        Message.author_id)."""
        resp = await self._http.get(
            f"{self.base_url}/company/v1/users/me/", headers=self._auth_headers()
        )
        self._raise_for_status(resp)
        return CurrentUser.from_dict(resp.json())

    # --- REST: chats & messages ---
    async def list_chats(
        self,
        *,
        type: str | None = None,
        external_statuses: str | None = None,
        limit: int | None = None,
    ) -> list[Chat]:
        params: dict[str, Any] = {}
        if type is not None:
            params["type"] = type
        if external_statuses is not None:
            params["externalStatuses"] = external_statuses
        if limit is not None:
            params["limit"] = limit
        resp = await self._http.get(
            f"{self.base_url}/messenger/v1/chats", headers=self._auth_headers(), params=params
        )
        self._raise_for_status(resp)
        return [Chat.from_dict(c) for c in chat_items(resp.json())]

    async def get_messages(
        self,
        chat_id: str,
        *,
        limit: int = 50,
        first_timestamp: int | None = None,
        last_timestamp: int | None = None,
        unread_first: bool | None = None,
    ) -> list[Message]:
        params: dict[str, Any] = {"chatId": chat_id, "limit": limit}
        if first_timestamp is not None:
            params["firstTimestamp"] = first_timestamp
        if last_timestamp is not None:
            params["lastTimestamp"] = last_timestamp
        if unread_first is not None:
            params["unreadFirst"] = str(unread_first).lower()
        resp = await self._http.get(
            f"{self.base_url}/messenger/v1/messages/", headers=self._auth_headers(), params=params
        )
        self._raise_for_status(resp)
        return [Message.from_dict(m) for m in resp.json()]

    async def get_pinned_messages(self, chat_id: str) -> list[Message]:
        resp = await self._http.get(
            f"{self.base_url}/messenger/v1/messages/getPinnedMessages/",
            headers=self._auth_headers(),
            params={"chatId": chat_id},
        )
        self._raise_for_status(resp)
        return [Message.from_dict(m) for m in resp.json()]

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        """Authenticated REST call; returns the decoded JSON body (None if empty)."""
        resp = await self._http.request(
            method, f"{self.base_url}{path}", headers=self._auth_headers(), **kwargs
        )
        self._raise_for_status(resp)
        return resp.json() if resp.content else None

    async def get_chat(self, chat_id: str) -> Chat:
        return Chat.from_dict(await self._request("GET", f"/messenger/v1/chats/{chat_id}"))

    async def get_message(self, message_id: str) -> Message:
        return Message.from_dict(await self._request("GET", f"/messenger/v1/messages/{message_id}"))

    async def go_to_message(self, message_id: str) -> list[Message]:
        """Window of messages around `message_id` (used to jump to a search hit)."""
        data = await self._request("GET", f"/messenger/v1/messages/{message_id}/goToMessage/")
        return [Message.from_dict(m) for m in data]

    # --- REST: search ---
    async def search_messages(self, query: str) -> list[Message]:
        """Search messages across all chats the user can see."""
        data = await self._request(
            "GET", "/messenger/v1/search/messages", params={"query": query}
        )
        return [Message.from_dict(m) for m in data]

    async def search_in_chat(
        self, chat_id: str, query: str, *, page: int | None = None
    ) -> SearchResults:
        params: dict[str, Any] = {"query": query}
        if page is not None:
            params["page"] = page
        return SearchResults.from_dict(
            await self._request("GET", f"/messenger/v1/search/{chat_id}", params=params)
        )

    # --- REST: notes ---
    async def list_notes(self, chat_id: str) -> list[Note]:
        data = await self._request("GET", "/messenger/v1/notes", params={"chatId": chat_id})
        return [Note.from_dict(n) for n in data]

    async def create_note(self, chat_id: str, text: str) -> Note:
        """Also posts a SYSTEM message (meta.entity == "note") into the chat."""
        data = await self._request(
            "POST", "/messenger/v1/notes", json={"chatId": chat_id, "text": text}
        )
        return Note.from_dict(data)

    async def update_note(self, note_id: str, text: str) -> Note:
        data = await self._request(
            "PATCH", f"/messenger/v1/notes/{note_id}", json={"text": text}
        )
        return Note.from_dict(data)

    async def delete_note(self, note_id: str) -> Note:
        return Note.from_dict(await self._request("DELETE", f"/messenger/v1/notes/{note_id}"))

    # --- REST: scheduled messages ---
    async def list_scheduled_messages(
        self, chat_id: str, *, status: str = "pending"
    ) -> list[ScheduledMessage]:
        data = await self._request(
            "GET",
            f"/messenger/v1/chats/{chat_id}/scheduled-messages",
            params={"status": status},
        )
        return [ScheduledMessage.from_dict(m) for m in data]

    async def schedule_message(
        self,
        chat_id: str,
        text: str,
        send_at: int,
        *,
        mentioned: list[Any] | None = None,
        attached_files: list[Attachment] | list[dict[str, Any]] | None = None,
        message_id: str | None = None,
    ) -> ScheduledMessage:
        """send_at is a unix timestamp in milliseconds."""
        files = [a.to_payload() if isinstance(a, Attachment) else a for a in attached_files or []]
        data = await self._request(
            "POST",
            f"/messenger/v1/chats/{chat_id}/scheduled-messages",
            json=scheduled_message_payload(
                text, send_at, mentioned=mentioned, attached_files=files, message_id=message_id
            ),
        )
        return ScheduledMessage.from_dict(data)

    async def update_scheduled_message(
        self,
        scheduled_id: str,
        *,
        text: str | None = None,
        send_at: int | None = None,
        mentioned: list[Any] | None = None,
    ) -> ScheduledMessage:
        data = await self._request(
            "PATCH",
            f"/messenger/v1/scheduled-messages/{scheduled_id}",
            json=scheduled_message_update(text=text, send_at=send_at, mentioned=mentioned),
        )
        return ScheduledMessage.from_dict(data)

    async def send_scheduled_message_now(self, scheduled_id: str) -> ScheduledMessage:
        """The scheduled id becomes the id of the delivered Message."""
        data = await self._request(
            "POST", f"/messenger/v1/scheduled-messages/{scheduled_id}/send-now"
        )
        return ScheduledMessage.from_dict(data)

    async def cancel_scheduled_message(self, scheduled_id: str) -> ScheduledMessage:
        """Returns the record with status == "cancelled"."""
        data = await self._request("DELETE", f"/messenger/v1/scheduled-messages/{scheduled_id}")
        return ScheduledMessage.from_dict(data)

    # --- REST: quick replies ---
    async def list_quick_replies(
        self,
        *,
        type: str = "messenger",
        page: int = 1,
        list_size: int | str = 20,
        query: str = "",
    ) -> list[QuickReply]:
        """list_size may be "all" to skip pagination."""
        data = await self._request(
            "GET",
            "/messenger/v1/quick-replies",
            params={"type": type, "page": page, "list": list_size, "q": query},
        )
        return [QuickReply.from_dict(r) for r in data["data"]]

    async def get_quick_reply(self, reply_id: str) -> QuickReply:
        return QuickReply.from_dict(
            await self._request("GET", f"/messenger/v1/quick-replies/{reply_id}")
        )

    async def create_quick_reply(self, name: str, message: str, **kwargs: Any) -> QuickReply:
        data = await self._request(
            "POST", "/messenger/v1/quick-replies", json=quick_reply_payload(name, message, **kwargs)
        )
        return QuickReply.from_dict(data)

    async def update_quick_reply(
        self, reply_id: str, name: str, message: str, **kwargs: Any
    ) -> QuickReply:
        data = await self._request(
            "PATCH",
            f"/messenger/v1/quick-replies/{reply_id}",
            json={**quick_reply_payload(name, message, **kwargs), "messageFormat": "markdown"},
        )
        return QuickReply.from_dict(data)

    async def set_quick_reply_status(self, reply_id: str, active: bool) -> QuickReply:
        status = "active" if active else "inactive"
        data = await self._request(
            "PATCH", f"/messenger/v1/quick-replies/{reply_id}/status/{status}"
        )
        return QuickReply.from_dict(data)

    async def delete_quick_reply(self, reply_id: str) -> None:
        await self._request("DELETE", f"/messenger/v1/quick-replies/{reply_id}")

    # --- REST: custom mention groups ---
    async def list_mention_groups(self) -> list[MentionGroup]:
        data = await self._request("GET", "/messenger/v1/mentions")
        return [MentionGroup.from_dict(g) for g in data]

    async def create_mention_group(
        self,
        name: str,
        *,
        users: Iterable[int] = (),
        groups: Iterable[Any] = (),
        departments: Iterable[Any] = (),
    ) -> MentionGroup:
        data = await self._request(
            "POST",
            "/messenger/v1/mentions",
            json=mention_group_payload(name, users=users, groups=groups, departments=departments),
        )
        return MentionGroup.from_dict(data)

    async def update_mention_group(self, group_id: str, **fields: Any) -> MentionGroup:
        """fields are the raw API keys to change, e.g. users=[...], name="..."."""
        data = await self._request("PATCH", f"/messenger/v1/mentions/{group_id}", json=fields)
        return MentionGroup.from_dict(data)

    async def delete_mention_group(self, group_id: str) -> MentionGroup:
        return MentionGroup.from_dict(
            await self._request("DELETE", f"/messenger/v1/mentions/{group_id}")
        )

    # --- REST: user settings & directory ---
    async def get_user_settings(self) -> UserSettings:
        data = await self._request("GET", "/messenger/v1/user-settings")
        return UserSettings.from_dict(data[0] if isinstance(data, list) else data)

    async def update_user_settings(
        self,
        *,
        internal_sound: bool | None = None,
        external_sound: bool | None = None,
    ) -> UserSettings:
        body: dict[str, Any] = {}
        if internal_sound is not None:
            body["isInternalMsgSoundEnabled"] = internal_sound
        if external_sound is not None:
            body["isExternalMsgSoundEnabled"] = external_sound
        return UserSettings.from_dict(
            await self._request("PATCH", "/messenger/v1/user-settings", json=body)
        )

    async def list_users(self) -> list[User]:
        """All company users. Chat members/mentions use User.auth_user_id."""
        data = await self._request(
            "GET", "/company/v1/users", params={"list": "all", "show": "all"}
        )
        return [User.from_dict(u) for u in data]

    async def get_online_users(self) -> dict[int, dict[str, Any]]:
        """Presence keyed by User.id: {"isOnline": bool, "lastSeenAt": unix seconds | None}."""
        data = await self._request("GET", "/company/v1/users/online")
        return {int(k): v for k, v in data.items()}

    # --- REST: notifications ---
    async def list_notifications(
        self, *, unread_only: bool = False, service: str | None = None
    ) -> list[Notification]:
        """The server returns every notification at once, newest first, and ignores
        paging/filter parameters; `unread_only` and `service` filter client-side
        (`service` is the normalized Notification.service, e.g. "tasks")."""
        data = await self._request("GET", "/notifications/v1/notifications")
        items = [Notification.from_dict(n) for n in data]
        if unread_only:
            items = [n for n in items if not n.read]
        if service is not None:
            items = [n for n in items if n.service == service]
        return items

    async def mark_notifications_read(self, notifications: Iterable[Notification]) -> None:
        """Mark the given notifications read. No-op for an empty list (the server
        rejects an empty filter with 400)."""
        items = list(notifications)
        if items:
            await self._request(
                "POST", "/notifications/v1/notifications/mark-as-read", json=mark_read_payload(items)
            )

    async def mark_notification_read(self, notification: Notification) -> None:
        await self.mark_notifications_read([notification])

    async def mark_all_notifications_read(self) -> int:
        """Marks every unread notification read; returns how many there were."""
        unread = await self.list_notifications(unread_only=True)
        await self.mark_notifications_read(unread)
        return len(unread)

    async def get_notification_settings(self) -> list[NotificationSetting]:
        """Preferences matrix: one NotificationSetting per (service, channel)."""
        data = await self._request("GET", "/notifications/v1/settings")
        return [NotificationSetting.from_dict(s) for s in data]

    async def update_notification_settings(
        self, settings: Iterable[NotificationSetting]
    ) -> list[NotificationSetting]:
        """Upsert the given cells (matched by service + recipient_type); cells you do
        not pass are left alone. Returns the full settings after the change."""
        data = await self._request(
            "POST",
            "/notifications/v1/settings",
            json={"settings": [s.to_payload() for s in settings]},
        )
        return [NotificationSetting.from_dict(s) for s in data]

    async def set_notification_setting(
        self,
        service: str,
        recipient_type: str,
        enabled: bool,
        *,
        entity: str | None = None,
        action: str | None = None,
    ) -> list[NotificationSetting]:
        """Flip one flag: a whole service/channel cell, one entity, or one action of an
        entity, e.g. set_notification_setting("tasks", "email", False, entity="task",
        action="comment.create"). Only the targeted flag is changed."""
        changed = apply_notification_setting(
            await self.get_notification_settings(),
            service,
            recipient_type,
            enabled,
            entity=entity,
            action=action,
        )
        return await self.update_notification_settings(changed)

    async def register_web_push(
        self, endpoint: str, p256dh: str, auth: str, expiration_time: int | None = None
    ) -> bool:
        """Register a browser Web Push subscription (what PushManager.subscribe() returns)."""
        data = await self._request(
            "POST",
            "/notifications/v1/push-notifications/web",
            json={
                "endpoint": endpoint,
                "expirationTime": expiration_time,
                "keys": {"p256dh": p256dh, "auth": auth},
            },
        )
        return bool(data)

    async def upload_attachment(self, message_id: str, file_path: str) -> Attachment:
        with open(file_path, "rb") as f:
            files = {"files[]": (os.path.basename(file_path), f)}
            data = {"entityType": "chat_message", "entityId": message_id}
            resp = await self._http.post(
                f"{self.base_url}/files/v1/files",
                headers=self._auth_headers(),
                data=data,
                files=files,
            )
        self._raise_for_status(resp)
        return Attachment.from_dict(resp.json()["data"][0])

    # --- REST: reactions (grpc-web) ---
    def _grpc_author_id(self) -> int:
        if not self.jwt:
            raise AuthError("Not authenticated: call login() or pass jwt=")
        return decode_jwt_claims(self.jwt)["id"]

    async def _grpc_post(self, method: str, body: str) -> str:
        headers = {
            **self._auth_headers(),
            "Content-Type": "application/grpc-web-text",
            "Accept": "application/grpc-web-text",
            "X-Grpc-Web": "1",
        }
        resp = await self._http.post(
            f"{self.base_url}/reaction.ReactionsAPI/{method}", headers=headers, content=body
        )
        self._raise_for_status(resp)
        return resp.text

    async def add_reaction(self, message_id: str, emoji: str) -> None:
        """emoji is a single emoji character, e.g. '\U0001F44D' (thumbs up)."""
        body = encode_add_reaction_request(self._grpc_author_id(), emoji, message_id)
        await self._grpc_post("AddReaction", body)

    async def remove_reaction(self, reaction_id: str) -> None:
        """reaction_id is Reaction.id, as returned by get_reactions()."""
        body = encode_delete_reaction_request(reaction_id)
        await self._grpc_post("DeleteReaction", body)

    async def get_reactions(self, message_ids: list[str]) -> list[Reaction]:
        body = encode_get_entities_reactions_request(message_ids)
        resp_text = await self._grpc_post("GetEntitiesReactions", body)
        return decode_reactions_response(resp_text)

    # --- realtime (Socket.IO over the messenger websocket) ---
    async def connect(self, timeout: float = 10.0) -> None:
        if not self.jwt:
            raise AuthError("Not authenticated: call login() or pass jwt=")
        await self._sio.connect(
            self.base_url,
            socketio_path=self.socketio_path,
            auth={"token": self.jwt},
            transports=["websocket"],
            wait_timeout=timeout,
        )

    async def disconnect(self) -> None:
        await self._sio.disconnect()

    async def wait(self) -> None:
        """Block, dispatching realtime events until disconnect()."""
        await self._sio.wait()

    def on_message(self, callback: Callable[[Message], Awaitable[None] | None]) -> None:
        async def handler(data: dict[str, Any]) -> None:
            result = callback(Message.from_dict(data))
            if inspect.isawaitable(result):
                await result

        self._sio.on("createMessage", handler)

    def on_typing_start(self, callback: Callable[[str, int], Awaitable[None] | None]) -> None:
        async def handler(data: dict[str, Any]) -> None:
            result = callback(data["chatId"], data["userId"])
            if inspect.isawaitable(result):
                await result

        self._sio.on("userTypingStart", handler)

    def on_typing_end(self, callback: Callable[[str, int], Awaitable[None] | None]) -> None:
        async def handler(data: dict[str, Any]) -> None:
            result = callback(data["chatId"], data["userId"])
            if inspect.isawaitable(result):
                await result

        self._sio.on("userTypingEnd", handler)

    async def create_chat(
        self,
        member_ids: Iterable[int],
        *,
        name: str = "",
        type: str = "DIRECT",
        timeout: float = 10.0,
    ) -> Chat:
        payload = {
            "members": list(member_ids),
            "name": name,
            "type": type,
            "id": str(uuid.uuid4()),
            "timestamp": int(time.time() * 1000),
            "pictureUrl": "",
            "pinned": False,
            "unreadMentions": [],
        }
        result = await self._sio.call("createChat", payload, timeout=timeout)
        return Chat.from_dict(result)

    async def send_message(
        self,
        chat_id: str,
        text: str = "",
        *,
        attached_files: list[Attachment] | list[dict[str, Any]] | None = None,
        mentioned: list[Any] | None = None,
        message_id: str | None = None,
        parent_message: str | None = None,
        timeout: float = 10.0,
    ) -> Message:
        """parent_message is the id of the message being replied to (optional)."""
        payload: dict[str, Any] = {
            "id": message_id or str(uuid.uuid4()),
            "message": text,
            "chatId": chat_id,
            "type": "MESSAGE",
            "mentioned": mentioned or [],
        }
        if attached_files:
            payload["attachedFiles"] = [
                a.to_payload() if isinstance(a, Attachment) else a for a in attached_files
            ]
        if parent_message:
            payload["parentMessage"] = parent_message
        result = await self._sio.call("createMessage", payload, timeout=timeout)
        return Message.from_dict(result)

    async def send_attachment(
        self, chat_id: str, file_path: str, *, text: str = "", timeout: float = 10.0
    ) -> Message:
        message_id = str(uuid.uuid4())
        attachment = await self.upload_attachment(message_id, file_path)
        return await self.send_message(
            chat_id, text, attached_files=[attachment], message_id=message_id, timeout=timeout
        )

    async def edit_message(self, message: Message, text: str) -> None:
        """Fire-and-forget: the server does not send back an ack for edits."""
        await self._sio.emit(
            "updateMessage",
            {
                "id": message.id,
                "chatId": message.chat_id,
                "type": message.type,
                "message": text,
                "mentioned": message.mentioned,
                "attachedFiles": [a.to_payload() for a in message.attached_files],
                "updateTimestamp": int(time.time() * 1000),
            },
        )

    async def delete_message(self, message_id: str, timeout: float = 10.0) -> Message:
        result = await self._sio.call("deleteMessage", message_id, timeout=timeout)
        return Message.from_dict(result)

    async def pin_message(self, message_id: str) -> None:
        await self._sio.emit("pinMessage", {"id": message_id})

    async def unpin_message(self, message_id: str) -> None:
        await self._sio.emit("unpinMessage", {"id": message_id})

    async def forward_message(
        self, message: Message, target_chat_id: str, timeout: float = 10.0
    ) -> Message:
        payload = {
            "id": str(uuid.uuid4()),
            "message": "",
            "chatId": target_chat_id,
            "type": "MESSAGE",
            "mentioned": [],
            "ref": {
                "chatId": message.chat_id,
                "authorId": message.author_id,
                "messageId": message.id,
            },
        }
        result = await self._sio.call("createMessage", payload, timeout=timeout)
        return Message.from_dict(result)

    async def typing_start(self, chat_id: str) -> None:
        await self._sio.emit("userTypingStart", chat_id)

    async def typing_end(self, chat_id: str) -> None:
        await self._sio.emit("userTypingEnd", chat_id)

    # --- chat management (Socket.IO) ---
    async def update_chat(
        self,
        chat: Chat,
        *,
        name: str | None = None,
        picture_url: str | None = None,
        anyone_can_change_members: bool | None = None,
    ) -> None:
        """Rename / change picture / toggle "anyone can invite" on a group chat.
        Fire-and-forget: the server answers with an `updateChat` event, no ack."""
        await self._sio.emit(
            "updateChat",
            update_chat_payload(
                chat,
                name=name,
                picture_url=picture_url,
                anyone_can_change_members=anyone_can_change_members,
            ),
        )

    async def add_members(
        self, chat_id: str, member_ids: Iterable[int], timeout: float = 10.0
    ) -> Chat:
        """member_ids are User.auth_user_id values."""
        result = await self._sio.call(
            "addMembers", members_payload(chat_id, member_ids), timeout=timeout
        )
        return Chat.from_dict(result)

    async def delete_members(
        self, chat_id: str, member_ids: Iterable[int], timeout: float = 10.0
    ) -> Chat:
        result = await self._sio.call(
            "deleteMembers", members_payload(chat_id, member_ids), timeout=timeout
        )
        return Chat.from_dict(result)

    async def delete_chat(self, chat_id: str, timeout: float = 10.0) -> Chat:
        """Deletes the chat and all its messages for everyone. Irreversible."""
        return Chat.from_dict(await self._sio.call("deleteChat", chat_id, timeout=timeout))

    async def mute_chat(
        self, chat_id: str, until: MuteUntil = "forever", timeout: float = 10.0
    ) -> Any:
        """`until`: unix timestamp in ms, or "forever". Returns the mute record."""
        return await self._sio.call("muteChat", mute_payload(chat_id, until), timeout=timeout)

    async def unmute_chat(self, chat_id: str, timeout: float = 10.0) -> Any:
        return await self._sio.call("unmuteChat", chat_id, timeout=timeout)

    async def pin_chat(self, chat_id: str) -> None:
        """Pin to the top of the chat list (per user). Fire-and-forget."""
        await self._sio.emit("pinChat", chat_id)

    async def unpin_chat(self, chat_id: str) -> None:
        await self._sio.emit("unpinChat", chat_id)

    async def mark_chat_read(self, chat_id: str, timeout: float = 10.0) -> Any:
        return await self._sio.call("readAllMessages", chat_id, timeout=timeout)

    async def mark_all_chats_read(self, timeout: float = 10.0) -> Any:
        """Returns {"chatsIds": [...], "userId": ...} for the chats that were unread."""
        return await self._sio.call("readAllChatsMessages", timeout=timeout)

    async def mark_messages_read(self, chat_id: str, message_ids: Iterable[str]) -> None:
        """Fire-and-forget read receipt for specific messages."""
        await self._sio.emit("readMessages", read_messages_payload(chat_id, message_ids))

    async def set_chat_active(self, chat_id: str, active: bool, timeout: float = 10.0) -> Chat:
        """EXTERNAL chats: True takes an undistributed chat into work ("Відповісти"),
        False finishes the dialog."""
        result = await self._sio.call(
            "setActiveChatValue", {"id": chat_id, "value": active}, timeout=timeout
        )
        return Chat.from_dict(result)

    async def transfer_chat(
        self, chat_id: str, to_member_id: int, *, from_member_id: int, timeout: float = 10.0
    ) -> Chat:
        """EXTERNAL chats ("Перенаправити"): hand the chat over to another employee.
        The web client does exactly addMembers + deleteMembers."""
        await self.add_members(chat_id, [to_member_id], timeout=timeout)
        return await self.delete_members(chat_id, [from_member_id], timeout=timeout)

    # --- generic realtime events ---
    def on_event(self, event: str, callback: Callable[[Any], Awaitable[None] | None]) -> None:
        """Subscribe to any server event by name, e.g. "updateChat", "addMembers",
        "deleteMembers", "deleteChat", "muteChat", "chatUpserted", "readAllMessages",
        "scheduledMessageCreated", "scheduledMessageUpdated". The callback receives
        the raw decoded payload and may be sync or async."""

        async def handler(data: Any = None) -> None:
            result = callback(data)
            if inspect.isawaitable(result):
                await result

        self._sio.on(event, handler)

    # --- notifications realtime (separate Socket.IO endpoint) ---
    async def connect_notifications(self, timeout: float = 10.0) -> None:
        """Connect to the notifications socket (wss://sns.<domain>/notifications-websocket/)."""
        if not self.jwt:
            raise AuthError("Not authenticated: call login() or pass jwt=")
        await self._notif_sio.connect(
            self.notifications_url,
            socketio_path="notifications-websocket",
            auth={"token": self.jwt},
            transports=["websocket"],
            wait_timeout=timeout,
        )

    async def disconnect_notifications(self) -> None:
        await self._notif_sio.disconnect()

    def on_notification(
        self, callback: Callable[[Notification], Awaitable[None] | None]
    ) -> None:
        """A new notification was pushed (`pushNotification`). Check `Notification.show`:
        the web client skips ones with show == False."""

        async def handler(data: dict[str, Any]) -> None:
            result = callback(Notification.from_dict(data))
            if inspect.isawaitable(result):
                await result

        self._notif_sio.on("pushNotification", handler)

    def on_notifications_read(
        self, callback: Callable[[str | None], Awaitable[None] | None]
    ) -> None:
        """`onReadNotifications`: callback(notification_id), or callback(None) when all
        were marked read (from this or another session)."""

        async def handler(data: Any = None) -> None:
            result = callback(data)
            if inspect.isawaitable(result):
                await result

        self._notif_sio.on("onReadNotifications", handler)

    def on_notification_event(
        self, event: str, callback: Callable[[Any], Awaitable[None] | None]
    ) -> None:
        """Raw subscription on the notifications socket, e.g. "publish" (service
        broadcasts such as user_status) or "pushNotificationDesktopApp"."""

        async def handler(data: Any = None) -> None:
            result = callback(data)
            if inspect.isawaitable(result):
                await result

        self._notif_sio.on(event, handler)
