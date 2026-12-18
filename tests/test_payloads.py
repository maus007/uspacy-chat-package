from uspacy_chat import format_mention
from uspacy_chat._payloads import (
    members_payload,
    mute_payload,
    quick_reply_payload,
    read_messages_payload,
    scheduled_message_payload,
    scheduled_message_update,
    update_chat_payload,
)
from uspacy_chat.models import Chat


def test_format_mention():
    assert format_mention(2268, "Spartak Test") == "{@(2268)[Spartak Test]}"


def test_mute_payload_accepts_timestamp_or_forever():
    assert mute_payload("c1", "forever") == {"id": "c1", "muteUntil": "forever"}
    assert mute_payload("c1", 123)["muteUntil"] == 123


def test_members_and_read_payloads():
    assert members_payload("c1", (1, 2)) == {"id": "c1", "members": [1, 2]}
    assert read_messages_payload("c1", ["m1"]) == {"messagesIds": ["m1"], "chatId": "c1"}


def test_update_chat_payload_sends_whole_chat_with_changes():
    chat = Chat.from_dict(
        {"id": "c1", "name": "old", "type": "GROUP", "members": [1], "generalSettings": {"_id": "g"}}
    )
    payload = update_chat_payload(chat, name="new", anyone_can_change_members=True)
    assert payload["id"] == "c1"
    assert payload["name"] == "new"
    assert payload["members"] == [1]
    assert payload["generalSettings"] == {"_id": "g", "anyoneCanChangeMembers": True}
    assert chat.raw["name"] == "old"  # original is not mutated


def test_scheduled_message_payload_generates_id_and_omits_empty_files():
    p = scheduled_message_payload("hi", 1000)
    assert p["message"] == "hi" and p["sendAt"] == 1000 and p["mentioned"] == []
    assert p["id"] and "attachedFiles" not in p


def test_scheduled_message_update_only_includes_given_fields():
    assert scheduled_message_update(text="x") == {"message": "x", "mentioned": []}
    assert scheduled_message_update(send_at=5) == {"sendAt": 5}


def test_quick_reply_payload_defaults():
    p = quick_reply_payload("n", "m")
    assert p == {
        "name": "n",
        "message": "m",
        "status": "active",
        "mailTheme": "",
        "attachmentFiles": [],
        "type": "messenger",
    }


def test_notifications_socket_url_replaces_first_label_with_sns():
    from uspacy_chat._payloads import notifications_socket_url

    assert notifications_socket_url("https://stage5.staging.uspacy.tech") == "https://sns.staging.uspacy.tech"
    assert notifications_socket_url("https://acme.uspacy.eu/") == "https://sns.uspacy.eu"


def _setting(service="tasks", channel="email"):
    from uspacy_chat.models import NotificationSetting

    return NotificationSetting.from_dict(
        {
            "service": service,
            "recipient_type": channel,
            "value": True,
            "entities": [
                {
                    "entity": "task",
                    "value": True,
                    "actions": [{"action": "create", "value": True}, {"action": "remind", "value": True}],
                }
            ],
        }
    )


def test_mark_read_payload_includes_id_only_for_single_notification():
    from uspacy_chat._payloads import mark_read_payload
    from uspacy_chat.models import Notification

    a = Notification.from_dict({"id": "a", "createdAt": 1})
    b = Notification.from_dict({"id": "b", "createdAt": 2})
    assert mark_read_payload([a]) == {"filter": [{"createdAt": 1}], "notificationId": "a"}
    assert mark_read_payload([a, b]) == {"filter": [{"createdAt": 1}, {"createdAt": 2}]}


def test_apply_notification_setting_changes_only_the_targeted_flag():
    from uspacy_chat._payloads import apply_notification_setting

    cells = [_setting(), _setting(channel="portal")]
    changed = apply_notification_setting(cells, "tasks", "email", False, entity="task", action="create")
    assert changed == [cells[0]]
    flags = [a.value for a in cells[0].entities[0].actions]
    assert flags == [False, True]            # only "create" flipped
    assert cells[0].value is True and cells[0].entities[0].value is True
    assert all(a.value for a in cells[1].entities[0].actions)  # other channel untouched


def test_apply_notification_setting_levels_and_errors():
    import pytest

    from uspacy_chat._payloads import apply_notification_setting

    cells = [_setting()]
    apply_notification_setting(cells, "tasks", "email", False)
    assert cells[0].value is False
    apply_notification_setting(cells, "tasks", "email", False, entity="task")
    assert cells[0].entities[0].value is False
    with pytest.raises(ValueError):
        apply_notification_setting(cells, "tasks", "email", True, action="create")  # action needs entity
    with pytest.raises(ValueError):
        apply_notification_setting(cells, "crm", "email", True)
    with pytest.raises(ValueError):
        apply_notification_setting(cells, "tasks", "email", True, entity="nope")
