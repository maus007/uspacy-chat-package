"""Minimal hand-rolled grpc-web-text codec for the reaction.ReactionsAPI service.

There is no public .proto for this service; the wire format below was reverse-engineered
from real request/response bytes captured against a live uspacy portal. Only the two
operations needed for reactions (add + list) are implemented.
"""

from __future__ import annotations

import base64
import struct
from dataclasses import dataclass

ENTITY_TYPE_CHAT_MESSAGE = 4


def _encode_varint(value: int) -> bytes:
    out = bytearray()
    while True:
        b = value & 0x7F
        value >>= 7
        if value:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _decode_varint(data: bytes, index: int) -> tuple[int, int]:
    result = 0
    shift = 0
    while True:
        byte = data[index]
        result |= (byte & 0x7F) << shift
        index += 1
        if not (byte & 0x80):
            return result, index
        shift += 7


def _tag(field_no: int, wire_type: int) -> bytes:
    return _encode_varint((field_no << 3) | wire_type)


def _string_field(field_no: int, value: str) -> bytes:
    raw = value.encode("utf-8")
    return _tag(field_no, 2) + _encode_varint(len(raw)) + raw


def _varint_field(field_no: int, value: int) -> bytes:
    return _tag(field_no, 0) + _encode_varint(value)


def _message_field(field_no: int, payload: bytes) -> bytes:
    return _tag(field_no, 2) + _encode_varint(len(payload)) + payload


def _decode_message(data: bytes) -> list[tuple[int, int, object]]:
    fields = []
    i = 0
    while i < len(data):
        tag, i = _decode_varint(data, i)
        field_no, wire_type = tag >> 3, tag & 0x7
        if wire_type == 0:
            value, i = _decode_varint(data, i)
        elif wire_type == 2:
            length, i = _decode_varint(data, i)
            value = data[i : i + length]
            i += length
        elif wire_type in (1, 5):
            size = 8 if wire_type == 1 else 4
            value = data[i : i + size]
            i += size
        else:
            raise ValueError(f"unsupported protobuf wire type {wire_type}")
        fields.append((field_no, wire_type, value))
    return fields


def encode_grpc_web_text(message: bytes) -> str:
    frame = b"\x00" + struct.pack(">I", len(message)) + message
    return base64.b64encode(frame).decode("ascii")


def decode_grpc_web_text_messages(body_b64: str) -> list[bytes]:
    """Returns the payload of every non-trailer frame in a grpc-web-text response."""
    data = base64.b64decode(body_b64)
    messages = []
    i = 0
    while i < len(data):
        flag = data[i]
        length = struct.unpack(">I", data[i + 1 : i + 5])[0]
        payload = data[i + 5 : i + 5 + length]
        if not (flag & 0x80):
            messages.append(payload)
        i += 5 + length
    return messages


@dataclass
class Reaction:
    id: str
    author_id: int
    emoji_codepoint: int
    entity_type: int
    entity_id: str

    @property
    def emoji(self) -> str:
        return chr(self.emoji_codepoint)


def encode_add_reaction_request(author_id: int, emoji: str, entity_id: str) -> str:
    reaction = (
        _varint_field(2, author_id)
        + _varint_field(3, ord(emoji))
        + _varint_field(4, ENTITY_TYPE_CHAT_MESSAGE)
        + _string_field(5, entity_id)
    )
    return encode_grpc_web_text(_message_field(1, reaction))


def encode_delete_reaction_request(reaction_id: str) -> str:
    return encode_grpc_web_text(_string_field(1, reaction_id))


def encode_get_entities_reactions_request(entity_ids: list[str]) -> str:
    body = b"".join(_string_field(1, eid) for eid in entity_ids)
    body += _varint_field(2, ENTITY_TYPE_CHAT_MESSAGE)
    return encode_grpc_web_text(body)


def decode_reactions_response(body_b64: str) -> list[Reaction]:
    reactions = []
    for message in decode_grpc_web_text_messages(body_b64):
        for field_no, wire_type, value in _decode_message(message):
            if field_no != 1 or wire_type != 2:
                continue
            entry = dict((f[0], f[2]) for f in _decode_message(value))
            reactions.append(
                Reaction(
                    id=entry[1].decode("utf-8"),
                    author_id=entry[2],
                    emoji_codepoint=entry[3],
                    entity_type=entry[4],
                    entity_id=entry[5].decode("utf-8"),
                )
            )
    return reactions
