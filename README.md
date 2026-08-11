# uspacy-chat

Python-клієнт для чату uspacy (sync + async): REST для історії/списку чатів, вкладень і реакцій, Socket.IO для надсилання повідомлень і realtime-подій. Протокол реконструйовано за реальним трафіком (HAR + live-інспекція через chrome-devtools проти робочого тестового порталу), офіційної документації API немає.

## Встановлення

```bash
pip install -e .
```

## Синхронне використання

```python
from uspacy_chat import UspacyChatClient

client = UspacyChatClient("https://your-portal.uspacy.eu")
client.login("user@example.com", "password")

chats = client.list_chats()
messages = client.get_messages(chats[0].id, limit=50)

client.connect()
client.on_message(lambda msg: print(f"{msg.author_id}: {msg.message}"))

msg = client.send_message(chats[0].id, "Привіт!")
client.send_attachment(chats[0].id, "photo.jpg", text="Ось фото")
client.send_message(chats[0].id, "Відповідь", parent_message=msg.id)  # reply

client.edit_message(msg, "Привіт, оновлено!")
client.pin_message(msg.id)
client.add_reaction(msg.id, "\U0001F44D")
client.delete_message(msg.id)

client.wait()  # блокує потік, диспетчеризує вхідні події
```

## Асинхронне використання

```python
import asyncio
from uspacy_chat import AsyncUspacyChatClient

async def main():
    client = AsyncUspacyChatClient("https://your-portal.uspacy.eu")
    await client.login("user@example.com", "password")

    chats = await client.list_chats()
    await client.connect()

    async def on_message(msg):
        print(f"{msg.author_id}: {msg.message}")

    client.on_message(on_message)
    await client.send_message(chats[0].id, "Привіт!")

    await client.wait()

asyncio.run(main())
```

Замість `login()` можна передати вже наявний JWT: `UspacyChatClient(base_url, jwt="...")`.

## Що вміє пакет

### Автентифікація

- `login(email, password)` — POST `/auth/v1/auth/sign_in/`, повертає JWT.
- `get_current_user()` — профіль авторизованого користувача (`CurrentUser`). Має **два різні ID**: `id` (per-workspace ID, використовується в reactions) і `auth_user_id` (те саме значення, що й `Message.author_id` у повідомленнях чату) — це різні простори ID в одній системі, див. розділ "Протокол".

### Чати

- `list_chats(type=, external_statuses=, limit=)` — список чатів.
- `create_chat(member_ids, name=, type=)` — створення DIRECT/GROUP чату.

### Повідомлення

- `get_messages(chat_id, limit=, first_timestamp=, last_timestamp=, unread_first=)` — історія (пагінація за timestamp).
- `get_pinned_messages(chat_id)`.
- `send_message(chat_id, text, attached_files=, mentioned=, parent_message=)` — надсилання; `parent_message` — id повідомлення для відповіді (reply).
- `edit_message(message, text)` — редагування.
- `delete_message(message_id)`.
- `pin_message(message_id)` / `unpin_message(message_id)`.
- `forward_message(message, target_chat_id)` — пересилання в інший чат.

### Вкладення

- `upload_attachment(message_id, file_path)` / `send_attachment(chat_id, file_path, text=)`.

### Реакції

grpc-web `/reaction.ReactionsAPI/*`, задекодовано вручну без .proto — див. нижче.

- `add_reaction(message_id, emoji)` — `emoji` це один символ-емодзі, напр. `"\U0001F44D"`.
- `remove_reaction(reaction_id)` — `reaction_id` беруть з `get_reactions()`.
- `get_reactions(message_ids)` — повертає `list[Reaction]`.

### Realtime

- `connect()` / `disconnect()` / `wait()` — керування Socket.IO зʼєднанням (`wss://<domain>/messenger-websocket/`).
- `on_message(callback)` — вхідні повідомлення від інших учасників/сесій (охоплює також відповіді на pin/unpin — дивіться `msg.raw` за потреби).
- `on_typing_start(callback)` / `on_typing_end(callback)` — індикатори набору тексту, `callback(chat_id, user_id)`.
- `typing_start(chat_id)` / `typing_end(chat_id)`.

## Протокол (для довідки)

REST-запити авторизуються заголовком `Authorization: Bearer <jwt>`. Реалтайм — Socket.IO v4 з окремим шляхом (`socketio_path="messenger-websocket"`), автентифікація передається в payload CONNECT-пакета: `auth={"token": jwt}`, а не через заголовки.

Надсилання (`emit` з ack, тип пакета `42<id>`): `createChat`, `createMessage`, `deleteMessage`.
Fire-and-forget (`emit` без ack, тип `42`): `userTypingStart`/`userTypingEnd` (клієнт надсилає просто `chatId`-рядок), `updateMessage`, `pinMessage`/`unpinMessage`.
Вхідні broadcast-події (той самий канал повертає їх через `.on(...)`, коли дію виконує інший учасник/інша сесія користувача): `createMessage` (обʼєкт повідомлення), `userTypingStart`/`userTypingEnd` (обʼєкт `{chatId, userId}` — інша форма, ніж при відправці), а також echo для `pinMessage`/`unpinMessage`/`updateMessage`.

Reply — це `createMessage` з полем `parentMessage: <messageId>` (рядок при відправці; сервер повертає повний вкладений обʼєкт). Forward — це `createMessage` з полем `ref: {chatId, authorId, messageId}`, що вказує на оригінал.

**Reactions API** — окремий gRPC-сервіс (`content-type: application/grpc-web-text`, без HTTP/2/бінарного протоколу — просто base64 у POST-тілі). Немає публічного `.proto`, тож пакет містить мінімальний ручний protobuf-кодек (`_grpcweb.py`), реконструйований і перевірений байт-у-байт проти реальних запитів (AddReaction/DeleteReaction/GetEntitiesReactions), включно з живим round-trip тестом на тестовому порталі. Важлива деталь: `author_id` для реакцій — це поле `id` з JWT (внутрішній per-workspace ідентифікатор), а НЕ `authUserId`, яке messenger використовує для `authorId` у звичайних повідомленнях — це різні простори ID в одній системі.

## Відомі обмеження / не реалізовано

- **Групові чати** (перейменування, додавання/видалення учасників, вихід із чату, mute) — панель "Detailed information" на тестовому порталі заблокована тарифним планом, тому протокол цих дій не вдалося задокументувати достовірно. Не вгадувалось навмисно.
- **Статуси зовнішніх каналів** (assign/close/reopen для `type=EXTERNAL` чатів) — не досліджено; `list_chats(type="EXTERNAL", external_statuses=...)` для читання вже працює.
- **"Create a task" з повідомлення** — це інтеграція з CRM-модулем, а не чат-функціонал, свідомо не реалізовано.

## Тести

```bash
pip install -e ".[dev]"
pytest
```

Юніт-тести мокають REST-шар (`responses`/`respx`) і перевіряють grpc-web кодек проти реальних захоплених байтів (`tests/test_grpcweb.py`). Уся інша функціональність (REST + Socket.IO realtime: send/edit/delete/pin/reply/forward/reactions) пройшла ручну наскрізну перевірку на живому тестовому порталі, sync і async клієнтами.

## Відоме застереження (macOS + python.org Python)

Якщо `client.connect()` падає з `SSLCertVerificationError` — це типова проблема `websocket-client` на macOS-збірках Python з python.org (не бачить системний CA-стор). Рішення: `pip install certifi` (вже транзитивна залежність) і виставити `SSL_CERT_FILE` на її бандл:

```bash
export SSL_CERT_FILE=$(python -c "import certifi; print(certifi.where())")
```
