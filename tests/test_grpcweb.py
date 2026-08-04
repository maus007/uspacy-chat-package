from uspacy_chat._grpcweb import (
    decode_reactions_response,
    encode_add_reaction_request,
    encode_delete_reaction_request,
    encode_get_entities_reactions_request,
)

# Real request/response bytes captured against a live uspacy portal, used as golden vectors.

ADD_REACTION_REQUEST = "AAAAADAKLhABGITsByAEKiRiNWZmMjk3OS0zM2Y4LTQxYWQtOTM3MS04MGI0MTI3OTFmMjI="

GET_REACTIONS_REQUEST = "AAAAACgKJDg2ZjM5ZWU1LWM0ZjYtNGQzOC05OGE3LWNiMzQyZGM0OTFjNhAE"

DELETE_REACTION_REQUEST = (
    "AAAAADsKOUNoYXRNZXNzYWdlI2MxNWYxNWRlLTAyZjUtNDUwNC1iOWU5LTQwYWJlODk3NTc2OSMxIzEyODA3Nw=="
)

GET_REACTIONS_RESPONSE = (
    "AAAAAu0KaQo5Q2hhdE1lc3NhZ2UjODc1YWFlZTktMGJlOC00ZDE5LTk5ODItNGFlZjc5OGM3MWE1IzMjMTI4MDc3EAMYzegHIAQqJDg3NWFhZWU5LTBiZTgtNGQxOS05OTgyLTRhZWY3OThjNzFhNQpp"
    "CjlDaGF0TWVzc2FnZSMwMTk3MzE3MC1jNDVhLTRhYjYtOTFiNS1iZDJhYzZlZGFkMzIjMyMxMjgwNzcQAxjN6AcgBCokMDE5NzMxNzAtYzQ1YS00YWI2LTkxYjUtYmQyYWM2ZWRhZDMyCmkKOUNoYXRNZXNzYWdlIzAxOTczMTcwLWM0NWEtNGFiNi05MWI1LWJkMmFjNmVkYWQzMiMxIzEyODUxMhABGIDsByAEKiQwMTk3MzE3MC1jNDVhLTRhYjYtOTFiNS1iZDJhYzZlZGFkMzIKaQo5Q2hhdE1lc3NhZ2UjNjNhYzc0MmEtZjQ1Ni00ZjA3LTljYmMtMjQ3MmQzNzc1N2VjIzMjMTI4NTEzEAMYgewHIAQqJDYzYWM3NDJhLWY0NTYtNGYwNy05Y2JjLTI0NzJkMzc3NTdlYwppCjlDaGF0TWVzc2FnZSM0ZDdkYzFjZi0yMzM0LTQ3Y2UtODNlYy0wZTk5MGM0ZTM3MWIjMyMxMjgwNzcQAxjN6AcgBCokNGQ3ZGMxY2YtMjMzNC00N2NlLTgzZWMtMGU5OTBjNGUzNzFiCmkKOUNoYXRNZXNzYWdlI2U1N2U0ZmZkLWFlZDItNDM1Yy1iMjExLWY4Yjk3MDk3NjNhNCMzIzEyNzg4MRADGInnByAEKiRlNTdlNGZmZC1hZWQyLTQzNWMtYjIxMS1mOGI5NzA5NzYzYTQKaQo5Q2hhdE1lc3NhZ2UjODUzZWVhMjQtZThiNC00MDY1LWEwMjgtMGNjNjZhN2Q0YWEwIzMjMTI4NTEyEAMYgOwHIAQqJDg1M2VlYTI0LWU4YjQtNDA2NS1hMDI4LTBjYzY2YTdkNGFhMA=="
    "gAAAAB5ncnBjLXN0YXR1czowDQpncnBjLW1lc3NhZ2U6DQo="
)


def test_encode_add_reaction_matches_captured_bytes():
    body = encode_add_reaction_request(
        author_id=1, emoji="\U0001F604", entity_id="b5ff2979-33f8-41ad-9371-80b412791f22"
    )
    assert body == ADD_REACTION_REQUEST


def test_encode_get_entities_reactions_matches_captured_bytes():
    body = encode_get_entities_reactions_request(["86f39ee5-c4f6-4d38-98a7-cb342dc491c6"])
    assert body == GET_REACTIONS_REQUEST


def test_encode_delete_reaction_matches_captured_bytes():
    body = encode_delete_reaction_request(
        "ChatMessage#c15f15de-02f5-4504-b9e9-40abe8975769#1#128077"
    )
    assert body == DELETE_REACTION_REQUEST


def test_decode_reactions_response():
    reactions = decode_reactions_response(GET_REACTIONS_RESPONSE)
    assert len(reactions) == 7
    first = reactions[0]
    assert first.entity_id == "875aaee9-0be8-4d19-9982-4aef798c71a5"
    assert first.author_id == 3
    assert first.emoji_codepoint == 128077
    assert first.emoji == "\U0001F44D"
