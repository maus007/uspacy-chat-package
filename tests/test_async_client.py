import pytest
import respx
from httpx import Response

from uspacy_chat import AsyncUspacyChatClient

BASE_URL = "https://example.uspacy.eu"


@pytest.mark.asyncio
@respx.mock
async def test_login_sets_jwt():
    respx.post(f"{BASE_URL}/auth/v1/auth/sign_in/").mock(
        return_value=Response(200, json={"jwt": "abc.def.ghi", "refreshToken": "r.e.f"})
    )
    client = AsyncUspacyChatClient(BASE_URL)
    jwt = await client.login("user@example.com", "password")
    assert jwt == "abc.def.ghi"
    await client.aclose()


@pytest.mark.asyncio
@respx.mock
async def test_list_chats_parses_response():
    route = respx.get(f"{BASE_URL}/messenger/v1/chats").mock(
        return_value=Response(
            200,
            json=[
                {
                    "id": "chat-1",
                    "name": "Test Chat",
                    "type": "GROUP",
                    "members": [1, 2],
                    "ownerId": 1,
                    "active": True,
                    "pinned": False,
                    "unreadCount": 0,
                    "createdAt": 123,
                }
            ],
        )
    )
    client = AsyncUspacyChatClient(BASE_URL, jwt="token")
    chats = await client.list_chats()
    assert len(chats) == 1
    assert chats[0].id == "chat-1"
    assert route.calls.last.request.headers["Authorization"] == "Bearer token"
    await client.aclose()


@pytest.mark.asyncio
@respx.mock
async def test_async_search_in_chat_and_notes():
    respx.get(f"{BASE_URL}/messenger/v1/search/chat-1").mock(
        return_value=Response(
            200,
            json={
                "messages": [
                    {"id": "m1", "chatId": "chat-1", "authorId": 1, "message": "hi", "type": "MESSAGE"}
                ],
                "files": [],
                "links": [],
                "messagesMeta": {"total": 1, "currentPage": 1, "lastPage": 1},
            },
        )
    )
    note = {"id": "n1", "chatId": "chat-1", "text": "t", "authorId": 1, "createdAt": 1}
    respx.post(f"{BASE_URL}/messenger/v1/notes").mock(return_value=Response(201, json=note))
    client = AsyncUspacyChatClient(BASE_URL, jwt="token")
    results = await client.search_in_chat("chat-1", "hi")
    assert results.messages[0].id == "m1"
    assert (await client.create_note("chat-1", "t")).id == "n1"
    await client.aclose()


@pytest.mark.asyncio
@respx.mock
async def test_async_cancel_scheduled_message_uses_delete():
    route = respx.delete(f"{BASE_URL}/messenger/v1/scheduled-messages/s1").mock(
        return_value=Response(
            200,
            json={"id": "s1", "chatId": "c", "message": "x", "sendAt": 1, "status": "cancelled"},
        )
    )
    client = AsyncUspacyChatClient(BASE_URL, jwt="token")
    assert (await client.cancel_scheduled_message("s1")).status == "cancelled"
    assert route.called
    await client.aclose()
