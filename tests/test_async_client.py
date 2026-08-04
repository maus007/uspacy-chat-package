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
