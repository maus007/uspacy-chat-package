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
from .exceptions import ApiError, AuthError
from .models import Attachment, Chat, CurrentUser, Message


class AsyncUspacyChatClient:
    """Async client for the uspacy chat (REST + Socket.IO realtime)."""

    def __init__(
        self,
        base_url: str,
        jwt: str | None = None,
        timeout: float = 15.0,
        socketio_path: str = "messenger-websocket",
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.jwt = jwt
        self.refresh_token: str | None = None
        self.socketio_path = socketio_path
        self._http = httpx.AsyncClient(timeout=timeout)
        self._sio = socketio.AsyncClient()

    async def aclose(self) -> None:
        await self._http.aclose()
        if self._sio.connected:
            await self._sio.disconnect()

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
        return [Chat.from_dict(c) for c in resp.json()]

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
