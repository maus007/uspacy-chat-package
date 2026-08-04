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
