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


def _notification(**over):
    d = {
        "id": "n1",
        "recipient": 1,
        "createdAt": 1000,
        "topic": "custom",
        "type": "workers",
        "env": "production",
        "data": {
            "service": "news_feed-post",
            "action": "create",
            "show": True,
            "entity": {"title": "t", "mentioned": {"users": [1, 5]}},
        },
        "metadata": [],
        "read": False,
    }
    d.update(over)
    return d


def test_notification_normalizes_service_and_exposes_data_helpers():
    from uspacy_chat.models import Notification

    n = Notification.from_dict(_notification())
    assert n.service == "newsfeed"  # "news_feed-post" -> split on "-" and renamed
    assert n.action == "create"
    assert n.show is True
    assert n.created_at == 1000 and n.read is False
    assert n.mentions(5) is True
    assert n.mentions(7) is False


def test_notification_helpers_tolerate_missing_data():
    from uspacy_chat.models import Notification

    n = Notification.from_dict(_notification(data={}))
    assert (n.service, n.action, n.entity, n.show) == ("", "", {}, False)
    assert n.mentions(1) is False


def test_notification_setting_roundtrip_preserves_payload():
    from uspacy_chat.models import NotificationSetting

    d = {
        "service": "tasks",
        "recipient_type": "email",
        "value": True,
        "entities": [
            {
                "entity": "task",
                "value": True,
                "actions": [{"action": "create", "value": True}, {"action": "remind", "value": False}],
            }
        ],
    }
    s = NotificationSetting.from_dict(d)
    assert s.entities[0].actions[1].action == "remind"
    assert s.to_payload() == d  # "disabled" omitted when False
    assert NotificationSetting.from_dict({**d, "disabled": True}).to_payload()["disabled"] is True
