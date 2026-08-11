import responses

from uspacy_chat import UspacyChatClient

BASE_URL = "https://example.uspacy.eu"


@responses.activate
def test_login_sets_jwt():
    responses.add(
        responses.POST,
        f"{BASE_URL}/auth/v1/auth/sign_in/",
        json={"jwt": "abc.def.ghi", "refreshToken": "r.e.f", "expireInSeconds": 86400},
        status=200,
    )
    client = UspacyChatClient(BASE_URL)
    jwt = client.login("user@example.com", "password")
    assert jwt == "abc.def.ghi"
    assert client.jwt == "abc.def.ghi"
    assert client.refresh_token == "r.e.f"


@responses.activate
def test_list_chats_parses_response():
    responses.add(
        responses.GET,
        f"{BASE_URL}/messenger/v1/chats",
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
                "lastMessage": {
                    "id": "msg-1",
                    "chatId": "chat-1",
                    "authorId": 1,
                    "message": "hi",
                    "type": "MESSAGE",
                    "timestamp": 123,
                    "readBy": [],
                    "attachedFiles": [],
                    "mentioned": [],
                    "relations": [],
                },
            }
        ],
        status=200,
    )
    client = UspacyChatClient(BASE_URL, jwt="token")
    chats = client.list_chats()
    assert len(chats) == 1
    assert chats[0].id == "chat-1"
    assert chats[0].last_message.message == "hi"

    sent_headers = responses.calls[0].request.headers
    assert sent_headers["Authorization"] == "Bearer token"


@responses.activate
def test_get_messages_parses_response():
    responses.add(
        responses.GET,
        f"{BASE_URL}/messenger/v1/messages/",
        json=[
            {
                "id": "msg-1",
                "chatId": "chat-1",
                "authorId": 1,
                "message": "hello",
                "type": "MESSAGE",
                "timestamp": 123,
                "readBy": [2],
                "attachedFiles": [],
                "mentioned": [],
                "relations": [],
            }
        ],
        status=200,
    )
    client = UspacyChatClient(BASE_URL, jwt="token")
    messages = client.get_messages("chat-1", limit=50)
    assert len(messages) == 1
    assert messages[0].message == "hello"
    assert messages[0].read_by == [2]

    request_url = responses.calls[0].request.url
    assert "chatId=chat-1" in request_url
    assert "limit=50" in request_url


@responses.activate
def test_get_current_user_parses_both_id_namespaces():
    responses.add(
        responses.GET,
        f"{BASE_URL}/company/v1/users/me/",
        json={
            "id": 1,
            "authUserId": 3717,
            "email": [{"value": "user@example.com", "main": True}],
            "firstName": "Oleh",
            "lastName": "Kovalevskyi",
        },
        status=200,
    )
    client = UspacyChatClient(BASE_URL, jwt="token")
    me = client.get_current_user()
    assert me.id == 1
    assert me.auth_user_id == 3717
    assert me.email == "user@example.com"
    assert me.first_name == "Oleh"
