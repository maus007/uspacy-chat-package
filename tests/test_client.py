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


@responses.activate
def test_schedule_message_posts_expected_body():
    responses.add(
        responses.POST,
        f"{BASE_URL}/messenger/v1/chats/chat-1/scheduled-messages",
        json={
            "id": "s1",
            "chatId": "chat-1",
            "message": "later",
            "sendAt": 1000,
            "status": "pending",
            "authorId": 1,
        },
        status=201,
    )
    client = UspacyChatClient(BASE_URL, jwt="token")
    scheduled = client.schedule_message("chat-1", "later", 1000, message_id="s1")
    assert scheduled.status == "pending"

    import json

    body = json.loads(responses.calls[0].request.body)
    assert body == {"id": "s1", "message": "later", "mentioned": [], "sendAt": 1000}


@responses.activate
def test_notes_crud_urls_and_verbs():
    note = {"id": "n1", "chatId": "chat-1", "text": "t", "authorId": 1, "createdAt": 1}
    responses.add(responses.POST, f"{BASE_URL}/messenger/v1/notes", json=note, status=201)
    responses.add(responses.PATCH, f"{BASE_URL}/messenger/v1/notes/n1", json=note, status=200)
    responses.add(responses.DELETE, f"{BASE_URL}/messenger/v1/notes/n1", json=note, status=200)
    client = UspacyChatClient(BASE_URL, jwt="token")
    assert client.create_note("chat-1", "t").id == "n1"
    assert client.update_note("n1", "t2").id == "n1"
    assert client.delete_note("n1").id == "n1"


@responses.activate
def test_quick_reply_status_and_delete():
    reply = {"id": "q1", "name": "n", "message": "m", "status": "inactive", "type": "messenger"}
    responses.add(
        responses.PATCH,
        f"{BASE_URL}/messenger/v1/quick-replies/q1/status/inactive",
        json=reply,
        status=200,
    )
    responses.add(responses.DELETE, f"{BASE_URL}/messenger/v1/quick-replies/q1", status=200)
    client = UspacyChatClient(BASE_URL, jwt="token")
    assert client.set_quick_reply_status("q1", False).status == "inactive"
    assert client.delete_quick_reply("q1") is None  # empty body


@responses.activate
def test_list_quick_replies_unwraps_data_envelope():
    responses.add(
        responses.GET,
        f"{BASE_URL}/messenger/v1/quick-replies",
        json={
            "data": [{"id": "q1", "name": "n", "message": "m", "status": "active", "type": "messenger"}],
            "meta": {"total": 1},
        },
        status=200,
    )
    client = UspacyChatClient(BASE_URL, jwt="token")
    replies = client.list_quick_replies(list_size="all")
    assert [r.id for r in replies] == ["q1"]
    assert "list=all" in responses.calls[0].request.url


@responses.activate
def test_get_user_settings_unwraps_single_element_list():
    responses.add(
        responses.GET,
        f"{BASE_URL}/messenger/v1/user-settings",
        json=[{"authUserId": 5, "isInternalMsgSoundEnabled": True, "isExternalMsgSoundEnabled": False}],
        status=200,
    )
    client = UspacyChatClient(BASE_URL, jwt="token")
    assert client.get_user_settings().internal_sound_enabled is True


@responses.activate
def test_get_online_users_converts_keys_to_int():
    responses.add(
        responses.GET,
        f"{BASE_URL}/company/v1/users/online",
        json={"1": {"isOnline": True, "lastSeenAt": 10}},
        status=200,
    )
    client = UspacyChatClient(BASE_URL, jwt="token")
    assert client.get_online_users() == {1: {"isOnline": True, "lastSeenAt": 10}}


@responses.activate
def test_list_chats_unwraps_external_envelope_with_pinned_first():
    def chat(cid):
        return {"id": cid, "name": cid, "type": "EXTERNAL"}

    responses.add(
        responses.GET,
        f"{BASE_URL}/messenger/v1/chats",
        json={"pinned": [chat("p1")], "data": [chat("a"), chat("b")]},
        status=200,
    )
    client = UspacyChatClient(BASE_URL, jwt="token")
    chats = client.list_chats(type="EXTERNAL", external_statuses="active", limit=30)
    assert [c.id for c in chats] == ["p1", "a", "b"]


def _notif(nid, created, read, service="tasks"):
    return {
        "id": nid,
        "recipient": 1,
        "createdAt": created,
        "topic": "custom",
        "type": "task",
        "data": {"service": service, "action": "create", "show": True},
        "metadata": [],
        "read": read,
    }


@responses.activate
def test_list_notifications_filters_client_side():
    responses.add(
        responses.GET,
        f"{BASE_URL}/notifications/v1/notifications",
        json=[_notif("a", 3, False), _notif("b", 2, True), _notif("c", 1, False, service="automations")],
        status=200,
    )
    client = UspacyChatClient(BASE_URL, jwt="token")
    assert [n.id for n in client.list_notifications()] == ["a", "b", "c"]
    assert [n.id for n in client.list_notifications(unread_only=True)] == ["a", "c"]
    assert [n.id for n in client.list_notifications(service="automations")] == ["c"]
    assert "limit" not in responses.calls[0].request.url  # server ignores paging params


@responses.activate
def test_mark_all_notifications_read_posts_createdat_filter_for_unread_only():
    import json

    responses.add(
        responses.GET,
        f"{BASE_URL}/notifications/v1/notifications",
        json=[_notif("a", 3, False), _notif("b", 2, True), _notif("c", 1, False)],
        status=200,
    )
    responses.add(
        responses.POST, f"{BASE_URL}/notifications/v1/notifications/mark-as-read", status=201
    )
    client = UspacyChatClient(BASE_URL, jwt="token")
    assert client.mark_all_notifications_read() == 2
    body = json.loads(responses.calls[1].request.body)
    assert body == {"filter": [{"createdAt": 3}, {"createdAt": 1}]}


@responses.activate
def test_mark_notifications_read_is_noop_for_empty_list():
    client = UspacyChatClient(BASE_URL, jwt="token")
    client.mark_notifications_read([])  # server would answer 400 for an empty filter
    assert len(responses.calls) == 0


@responses.activate
def test_set_notification_setting_posts_only_changed_cell():
    import json

    cell = lambda ch: {
        "service": "tasks",
        "recipient_type": ch,
        "value": True,
        "entities": [{"entity": "task", "value": True, "actions": [{"action": "create", "value": True}]}],
    }
    responses.add(
        responses.GET, f"{BASE_URL}/notifications/v1/settings", json=[cell("email"), cell("portal")], status=200
    )
    responses.add(
        responses.POST, f"{BASE_URL}/notifications/v1/settings", json=[cell("email"), cell("portal")], status=201
    )
    client = UspacyChatClient(BASE_URL, jwt="token")
    client.set_notification_setting("tasks", "email", False, entity="task", action="create")
    body = json.loads(responses.calls[1].request.body)
    assert len(body["settings"]) == 1
    sent = body["settings"][0]
    assert sent["recipient_type"] == "email"
    assert sent["entities"][0]["actions"][0]["value"] is False


@responses.activate
def test_register_web_push_body_shape():
    import json

    responses.add(
        responses.POST, f"{BASE_URL}/notifications/v1/push-notifications/web", json=True, status=201
    )
    client = UspacyChatClient(BASE_URL, jwt="token")
    assert client.register_web_push("https://fcm/x", "P", "A") is True
    assert json.loads(responses.calls[0].request.body) == {
        "endpoint": "https://fcm/x",
        "expirationTime": None,
        "keys": {"p256dh": "P", "auth": "A"},
    }
