from uspacy_chat.models import Message


def test_message_from_dict_with_parent_message():
    d = {
        "id": "m2",
        "chatId": "c1",
        "authorId": 1,
        "message": "a reply",
        "type": "MESSAGE",
        "timestamp": 100,
        "parentMessage": {
            "id": "m1",
            "chatId": "c1",
            "authorId": 1,
            "message": "original",
            "type": "MESSAGE",
            "timestamp": 50,
        },
    }
    msg = Message.from_dict(d)
    assert msg.parent_message is not None
    assert msg.parent_message.id == "m1"
    assert msg.parent_message.message == "original"


def test_message_from_dict_with_forward_ref():
    d = {
        "id": "m3",
        "chatId": "c2",
        "authorId": 1,
        "message": "",
        "type": "MESSAGE",
        "timestamp": 200,
        "ref": {"chatId": "c1", "authorId": 5, "messageId": "m1"},
    }
    msg = Message.from_dict(d)
    assert msg.forwarded_from is not None
    assert msg.forwarded_from.message_id == "m1"
    assert msg.forwarded_from.author_id == 5


def test_message_from_dict_update_timestamp():
    d = {
        "id": "m1",
        "chatId": "c1",
        "authorId": 1,
        "message": "edited",
        "type": "MESSAGE",
        "timestamp": 50,
        "updateTimestamp": 60,
    }
    msg = Message.from_dict(d)
    assert msg.update_timestamp == 60


def test_scheduled_message_from_dict():
    from uspacy_chat.models import ScheduledMessage

    d = {
        "id": "s1",
        "chatId": "c1",
        "message": "later",
        "sendAt": 1797601800000,
        "status": "sent",
        "authorId": 9,
        "sentMessageId": "s1",
    }
    s = ScheduledMessage.from_dict(d)
    assert (s.id, s.chat_id, s.send_at, s.status) == ("s1", "c1", 1797601800000, "sent")
    assert s.sent_message_id == "s1"


def test_user_settings_and_search_results_from_dict():
    from uspacy_chat.models import SearchResults, UserSettings

    us = UserSettings.from_dict(
        {"authUserId": 5, "isInternalMsgSoundEnabled": True, "isExternalMsgSoundEnabled": False}
    )
    assert us.internal_sound_enabled is True
    assert us.external_sound_enabled is False

    sr = SearchResults.from_dict(
        {
            "messages": [
                {"id": "m1", "chatId": "c1", "authorId": 1, "message": "x", "type": "MESSAGE"}
            ],
            "files": [],
            "links": [],
            "messagesMeta": {"total": 1, "currentPage": 1, "lastPage": 1},
        }
    )
    assert sr.messages[0].id == "m1"
    assert sr.messages_total == 1
    assert sr.files_total == 0


def test_user_prefers_main_email_and_exposes_auth_user_id():
    from uspacy_chat.models import User

    u = User.from_dict(
        {
            "id": 2,
            "authUserId": 2268,
            "firstName": "A",
            "lastName": "B",
            "email": [{"value": "x@y.z", "main": False}, {"value": "main@y.z", "main": True}],
        }
    )
    assert u.auth_user_id == 2268
    assert u.email == "main@y.z"


def test_chat_exposes_general_settings_and_assigned():
    from uspacy_chat.models import Chat

    c = Chat.from_dict(
        {
            "id": "c1",
            "name": "g",
            "type": "GROUP",
            "assigned": True,
            "generalSettings": {"anyoneCanChangeMembers": True},
        }
    )
    assert c.assigned is True
    assert c.general_settings["anyoneCanChangeMembers"] is True
