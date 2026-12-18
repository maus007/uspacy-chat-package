# API чату uspacy — довідник

Офіційної документації немає. Усе нижче реконструйовано з реального трафіку веб-клієнта (Chrome DevTools) і перевірено живими запитами на тестових порталах. Рядок «Перевірено» в кожному розділі каже, чим саме підтверджено.

Усі шляхи — відносно `https://<portal>` (наприклад `https://stage5.staging.uspacy.tech`). REST-запити авторизуються заголовком `Authorization: Bearer <jwt>`.

## Зміст

1. [Ідентифікатори — важливо](#1-ідентифікатори--важливо)
2. [Автентифікація та профіль](#2-автентифікація-та-профіль)
3. [Чати](#3-чати)
4. [Повідомлення](#4-повідомлення)
5. [Нотатки чату](#5-нотатки-чату)
6. [Заплановані повідомлення](#6-заплановані-повідомлення)
7. [Пошук](#7-пошук)
8. [Швидкі відповіді](#8-швидкі-відповіді)
9. [Групи згадок](#9-групи-згадок)
10. [Налаштування користувача та довідник співробітників](#10-налаштування-користувача-та-довідник-співробітників)
11. [Зовнішні канали](#11-зовнішні-канали)
12. [Реакції (gRPC-web)](#12-реакції-grpc-web)
13. [Realtime: Socket.IO](#13-realtime-socketio)
14. [Моделі даних](#14-моделі-даних)
15. [Не реалізовано / відомі прогалини](#15-не-реалізовано--відомі-прогалини)
16. [Сповіщення](#16-сповіщення)

---

## 1. Ідентифікатори — важливо

У системі **три різні простори ID користувачів**. Плутанина між ними — найчастіша помилка.

| Де зустрічається | Яке поле користувача | Звідки взяти |
|---|---|---|
| `Chat.members`, `Chat.owner_id`, `Message.author_id`, `Message.mentioned`, `addMembers`/`deleteMembers`, `createChat.members` | **`authUserId`** | `User.auth_user_id`, `CurrentUser.auth_user_id` |
| Ключі `/company/v1/users/online`, поле `users` у групах згадок (за значеннями) | **`id`** (внутрішній, per-workspace) | `User.id`, `CurrentUser.id` |
| `author_id` реакцій (gRPC) | **`id`** з клеймів JWT | `decode_jwt_claims(jwt)["id"]` |

Для чатів: `id` — UUID; для зовнішніх каналів — рядок на кшталт `echat_widget_telegram_<line>_<user>`.

Часові мітки повідомлень, чатів, `sendAt`, `muteUntil` — **мілісекунди** unix. `lastSeenAt` у presence — **секунди**.

---

## 2. Автентифікація та профіль

| Метод | Шлях | Python | Примітка |
|---|---|---|---|
| POST | `/auth/v1/auth/sign_in/` | `login(email, password)` | тіло `{email, password}` → `{jwt, refreshToken}` |
| GET | `/company/v1/users/me/` | `get_current_user()` | повертає обидва ID |

JWT живе ~24 год. Реалтайм-сокет приймає той самий токен у CONNECT-пакеті (`auth={"token": jwt}`), не в заголовках.

Перевірено: захоплено з UI + живі виклики.

---

## 3. Чати

### REST

| Метод | Шлях | Python |
|---|---|---|
| GET | `/messenger/v1/chats` | `list_chats(type=, external_statuses=, limit=)` |
| GET | `/messenger/v1/chats/{id}` | `get_chat(chat_id)` |

`list_chats(type="EXTERNAL", external_statuses="active"|"undistributed"|"inactive", limit=30)` повертає зовнішні чати. Для них сервер відповідає конвертом `{"pinned": [...], "data": [...]}`, а не масивом; `list_chats` розгортає його сам (закріплені першими).

### Socket.IO (дії над чатом)

Колонка «Ack» — чи сервер відповідає на подію (`так` → клієнт використовує `call`, `ні` → `emit`).

| Подія | Payload | Ack | Python |
|---|---|---|---|
| `createChat` | `{members:[authUserId…], name, type:"GROUP"\|"DIRECT", id:<uuid>, timestamp, pictureUrl:"", pinned:false, unreadMentions:[]}` | чат | `create_chat(member_ids, name=, type=)` |
| `updateChat` | **весь об'єкт чату** зі зміненими полями (`name`, `pictureUrl`, `generalSettings.anyoneCanChangeMembers`) | ні | `update_chat(chat, name=, picture_url=, anyone_can_change_members=)` |
| `addMembers` | `{id:<chatId>, members:[authUserId…]}` | чат | `add_members(chat_id, member_ids)` |
| `deleteMembers` | `{id:<chatId>, members:[authUserId…]}` | чат | `delete_members(chat_id, member_ids)` |
| `deleteChat` | `"<chatId>"` | чат | `delete_chat(chat_id)` — **незворотно**, видаляє всі повідомлення |
| `muteChat` | `{id:<chatId>, muteUntil: <ms> \| "forever"}` | запис mute | `mute_chat(chat_id, until="forever")` |
| `unmuteChat` | `"<chatId>"` | запис mute | `unmute_chat(chat_id)` |
| `pinChat` / `unpinChat` | `"<chatId>"` | ні | `pin_chat` / `unpin_chat` (закріплення в списку, per user) |
| `readAllMessages` | `"<chatId>"` | `{chatId,userId}` | `mark_chat_read(chat_id)` |
| `readAllChatsMessages` | без аргументів | `{chatsIds:[…], userId}` | `mark_all_chats_read()` |
| `readMessages` | `{messagesIds:[…], chatId}` | ні | `mark_messages_read(chat_id, message_ids)` |

Нюанси:
- Діалог «Редагувати» групи (назва, аватар, склад) і перемикач «Дозволити запрошувати нових користувачів» (→ `generalSettings.anyoneCanChangeMembers`) перевірялись лише під власником чату; права не-власників не досліджувались.
- Зміна складу в UI — це окремі `addMembers` і `deleteMembers`, а не `updateChat`; після них UI додатково шле `updateChat` з новим `members`.
- `addMembers`/`deleteMembers` породжують у чаті SYSTEM-повідомлення (`meta.entity="member"`, `meta.type="added"|"removed"`, `meta.body.entityId=<authUserId>`).
- Сервер не повертає `updateChat` відправнику як ack — зміну видно через `get_chat()` або подію від іншої сесії.

Перевірено: захоплено з UI (stage5) + живі виклики sync/async клієнтів.

---

## 4. Повідомлення

| Метод | Шлях | Python |
|---|---|---|
| GET | `/messenger/v1/messages/?chatId=&limit=&firstTimestamp=&lastTimestamp=&unreadFirst=` | `get_messages(chat_id, ...)` |
| GET | `/messenger/v1/messages/{id}` | `get_message(message_id)` |
| GET | `/messenger/v1/messages/{id}/goToMessage/` | `go_to_message(message_id)` — вікно повідомлень навколо цільового |
| GET | `/messenger/v1/messages/getPinnedMessages/?chatId=` | `get_pinned_messages(chat_id)` |
| POST | `/files/v1/files` (multipart `files[]`, `entityType=chat_message`, `entityId=<messageId>`) | `upload_attachment(message_id, path)` |

Socket.IO:

| Подія | Payload | Ack | Python |
|---|---|---|---|
| `createMessage` | `{id:<uuid>, message, chatId, type:"MESSAGE", mentioned:[…], attachedFiles?, parentMessage?, ref?}` | повідомлення | `send_message`, `send_attachment`, `forward_message` |
| `updateMessage` | `{id, chatId, type, message, mentioned, attachedFiles, updateTimestamp}` | ні | `edit_message(message, text)` |
| `deleteMessage` | `"<messageId>"` | повідомлення | `delete_message(message_id)` |
| `pinMessage` / `unpinMessage` | `{id:<messageId>}` | ні | `pin_message` / `unpin_message` |
| `userTypingStart` / `userTypingEnd` | `"<chatId>"` | ні | `typing_start` / `typing_end` |

**Відповідь (reply)** — `createMessage` з `parentMessage: "<messageId>"` (рядок; сервер повертає вкладений об'єкт). **Пересилання** — `createMessage` з `ref:{chatId, authorId, messageId}` і порожнім `message`.

**Згадки.** У тексті розмітка `{@(<authUserId>)[<ім'я>]}`, а в `mentioned` — список `authUserId`. Хелпер: `format_mention(user_id, name)`.

```python
text = f"{format_mention(2268, 'Spartak Test')} подивись"
client.send_message(chat_id, text, mentioned=[2268])
```

Згадка *групи згадок* чи *відділу* має іншу розмітку; її не захоплено (розділ 15).

Типи повідомлень: `MESSAGE` і `SYSTEM`. `SYSTEM` має `meta = {entity, type, body:{text, entityId, attachedFiles, url}, ...}`; відомі `entity`: `note` (`created`/`updated`/`deleted`), `member` (`added`/`removed`).

Пункти контекстного меню повідомлення в UI: Відповісти, Копіювати текст, Створити завдання, Копіювати посилання, Закріпити, Переслати, Редагувати, Вибрати, Видалити. «Копіювати …» — суто клієнтські; «Створити завдання» — інтеграція з модулем завдань/CRM (поза скоупом пакета); «Вибрати» дає масові переслати/видалити (клієнт робить звичайні `createMessage`/`deleteMessage` по кожному).

---

## 5. Нотатки чату

Приватні нотатки в панелі «Детальна інформація → Нотатки».

| Метод | Шлях | Тіло | Python |
|---|---|---|---|
| GET | `/messenger/v1/notes?chatId=` | | `list_notes(chat_id)` |
| POST | `/messenger/v1/notes` | `{chatId, text}` | `create_note(chat_id, text)` → 201 |
| PATCH | `/messenger/v1/notes/{id}` | `{text}` | `update_note(note_id, text)` |
| DELETE | `/messenger/v1/notes/{id}` | | `delete_note(note_id)` |

Нотатка: `{id, chatId, text, authorId, createdAt, messageId}`. Кожна зміна створює SYSTEM-повідомлення в чаті (`meta.entity="note"`), тож `messageId` змінюється при кожному редагуванні. Вкладки «Загальне» та «Історія» у панелі в UI позначені «Скоро» — їх ще немає.

---

## 6. Заплановані повідомлення

| Метод | Шлях | Тіло | Python |
|---|---|---|---|
| GET | `/messenger/v1/chats/{chatId}/scheduled-messages?status=pending` | | `list_scheduled_messages(chat_id, status="pending")` |
| POST | `/messenger/v1/chats/{chatId}/scheduled-messages` | `{id:<uuid>, message, mentioned:[], sendAt:<ms>, attachedFiles?}` | `schedule_message(chat_id, text, send_at, ...)` → 201 |
| PATCH | `/messenger/v1/scheduled-messages/{id}` | `{message, mentioned}` (і/або `sendAt`) | `update_scheduled_message(id, text=, send_at=)` |
| POST | `/messenger/v1/scheduled-messages/{id}/send-now` | без тіла | `send_scheduled_message_now(id)` |
| DELETE | `/messenger/v1/scheduled-messages/{id}` | | `cancel_scheduled_message(id)` |

Запис: `{id, chatId, portal, authorId, message, attachedFiles, mentioned, sendAt, status, createdAt, updatedAt, sentMessageId?}`. `status`: `pending` → `sent` | `cancelled`.

- `send-now` у відповіді ще показує `status:"pending"`; фактична відправка підтверджується подією `scheduledMessageUpdated` зі `status:"sent"` і `sentMessageId`.
- **id запланованого повідомлення стає id доставленого `Message`.**
- `DELETE` не видаляє запис, а переводить у `cancelled`.
- Події на сокеті: `scheduledMessageCreated`, `scheduledMessageUpdated`.
- UI-пресети часу: «Через годину», «Завтра о 09:00», «У понеділок о 09:00» — суто клієнтські, на сервер іде `sendAt`.

---

## 7. Пошук

| Метод | Шлях | Python |
|---|---|---|
| GET | `/messenger/v1/search/messages?query=` | `search_messages(query)` → `list[Message]` по всіх чатах |
| GET | `/messenger/v1/search/{chatId}?query=&page=` | `search_in_chat(chat_id, query, page=)` → `SearchResults` |

`search_in_chat` повертає `{messages, files, links, messagesMeta, filesMeta, linksMeta}`, кожна `*Meta` — `{total, currentPage, lastPage}`. Параметр `page` сервер приймає; семантику пагінації не перевіряно на великих вибірках. UI після кліку на результат викликає `go_to_message` і `get_chat` для чату результату.

---

## 8. Швидкі відповіді

Розділ «Швидкі відповіді» (`/chat/quickAnswers`), вкладки «Чати» (`type=messenger`) і «Листи» (пошта).

| Метод | Шлях | Python |
|---|---|---|
| GET | `/messenger/v1/quick-replies?type=messenger&page=&list=&q=&includeOutOfQuota=true&boolean_operator=OR` | `list_quick_replies(type=, page=, list_size=, query=)` |
| GET | `/messenger/v1/quick-replies/{id}` | `get_quick_reply(id)` |
| POST | `/messenger/v1/quick-replies` | `create_quick_reply(name, message)` → 201 |
| PATCH | `/messenger/v1/quick-replies/{id}` | `update_quick_reply(id, name, message)` |
| PATCH | `/messenger/v1/quick-replies/{id}/status/{active\|inactive}` | `set_quick_reply_status(id, active)` |
| DELETE | `/messenger/v1/quick-replies/{id}` | `delete_quick_reply(id)` (порожня відповідь) |

Список повертає конверт `{data:[…], meta:{currentPage, from, to, perPage, lastPage, total, totalActive}}`; `list=all` вимикає пагінацію. Тіло створення: `{name, message, status:"active", mailTheme:"", attachmentFiles:[], type:"messenger"}`; сервер додає `ownerId`, `portal`, `messageFormat:"markdown"`, `availableForUsers`, `availableInExternalLines`. «Створити копію» в UI — клієнтська (GET + POST). Фільтр «Доступна» в UI позначений «Скоро».

---

## 9. Групи згадок

Власні групи для `@`-згадок (вкладка «Групи» у списку згадок).

| Метод | Шлях | Python |
|---|---|---|
| GET | `/messenger/v1/mentions` | `list_mention_groups()` |
| POST | `/messenger/v1/mentions` | `create_mention_group(name, users=, groups=, departments=)` → 201 |
| PATCH | `/messenger/v1/mentions/{id}` | `update_mention_group(id, **fields)` |
| DELETE | `/messenger/v1/mentions/{id}` | `delete_mention_group(id)` |

Група: `{id, name, nameLower, type:"custom", entityId, users:[<id>…], groups:[], departments:[], ownerId, portal, createdAt, updatedAt}`. У `users` лежать малі числа (2, 23, 55…), що збігаються з `User.id` (внутрішній id), а не з `authUserId`; це висновок зі значень у реальних групах, окремо не перевірявся.

Перевірено: CRUD-виклики напряму (не захоплено з UI — окремого екрана керування групами не знайдено, лише «+ Створити» у списку згадок).

---

## 10. Налаштування користувача та довідник співробітників

| Метод | Шлях | Python |
|---|---|---|
| GET | `/messenger/v1/user-settings` | `get_user_settings()` (сервер повертає масив із одного елемента) |
| PATCH | `/messenger/v1/user-settings` | `update_user_settings(internal_sound=, external_sound=)` |
| GET | `/company/v1/users?list=all&show=all` | `list_users()` |
| GET | `/company/v1/users/online` | `get_online_users()` → `{User.id: {isOnline, lastSeenAt}}` |

Налаштування: `{authUserId, isInternalMsgSoundEnabled, isExternalMsgSoundEnabled, id}`. У UI це «Вимкнути/Увімкнути звук всіх чатів» (меню біля імені внизу списку). Один раз `PATCH` повернув 500 і одразу ж працював на повторі — на сервері можливий нестабільний збій.

`/company/v1/users` повертає також службових ботів інтеграцій (`is_app_bot: true`, `authUserId: 0`) — відфільтруйте їх перед використанням як учасників.

---

## 11. Зовнішні канали

Чати `type="EXTERNAL"` (Telegram, віджет сайту тощо). У UI три вкладки: **Активні**, **Нерозподілені**, **Неактивні** (відповідають `externalStatuses`).

| Дія в UI | Socket.IO | Python |
|---|---|---|
| «Відповісти» (взяти нерозподілений у роботу) | `setActiveChatValue {id, value:true}` → чат | `set_chat_active(chat_id, True)` |
| «Завершити діалог» (галочка в шапці) | `setActiveChatValue {id, value:false}` → чат | `set_chat_active(chat_id, False)` |
| «Перенаправити» (передати колезі) | `addMembers` новому + `deleteMembers` собі | `transfer_chat(chat_id, to_member_id, from_member_id=)` |
| «Додати до діалогу» | `addMembers` (за аналогією) | `add_members(...)` |

Після взяття в роботу сервер розсилає `chatUpserted` і SYSTEM-повідомлення «Користувач … був доданий до чату». Завершений чат, якщо клієнт напише знову, повертається в «Нерозподілені».

Читання окремих повідомлень зовнішнього чату — `readMessages {messagesIds, chatId}`. Для чату також існує `GET /messenger/v1/chat-entity-relations?chatId=` (зв'язок із сутностями CRM) — не обгорнуто.

---

## 12. Реакції (gRPC-web)

Окремий gRPC-сервіс `reaction.ReactionsAPI`, транспорт `application/grpc-web-text` (base64 у тілі POST). Мінімальний ручний protobuf-кодек у `_grpcweb.py` (без `.proto`).

| Метод gRPC | Python |
|---|---|
| `AddReaction` | `add_reaction(message_id, emoji)` |
| `DeleteReaction` | `remove_reaction(reaction_id)` |
| `GetEntitiesReactions` | `get_reactions(message_ids)` |

`author_id` реакцій — поле `id` з JWT (див. розділ 1). Веб-клієнт на нових SYSTEM-повідомленнях отримує від `GetEntitiesReactions` HTTP 415 — це особливість самого UI, на пакет не впливає.

---

## 13. Realtime: Socket.IO

Сервер: `wss://<portal>/messenger-websocket/` (Socket.IO v4, `transports=["websocket"]`), токен — `auth={"token": jwt}`. Для сповіщень веб-клієнт тримає другий сокет — `wss://sns.<domain>/notifications-websocket/`; див. [розділ 16](#16-сповіщення). Це окремі з'єднання: `connect()` не відкриває сокет сповіщень.

Формат кадрів: `42["event", payload]` — подія без ack; `42<n>["event", payload]` — подія з ack-id `n`; `43<n>[ackPayload]` — відповідь на неї.

Підписка на будь-яку подію:

```python
client.on_event("updateChat", lambda chat: print(chat["name"]))   # sync
client.on_event("deleteMembers", handler)                        # async: handler може бути sync або async
```

Відомі вхідні події (payload — «сирий» JSON):

| Подія | Коли | Типізований хендлер |
|---|---|---|
| `createMessage` | нове повідомлення (в т.ч. SYSTEM, notes, add/remove member, `send-now`) | `on_message` |
| `userTypingStart` / `userTypingEnd` | `{chatId, userId}` | `on_typing_start` / `on_typing_end` |
| `updateChat` | зміна чату іншою стороною / сервером | `on_event` |
| `addMembers` / `deleteMembers` | зміна складу | `on_event` |
| `deleteChat` | чат видалено (`"<chatId>"`) | `on_event` |
| `muteChat` / `unmuteChat` | запис mute | `on_event` |
| `chatUpserted` | зовнішній чат створено/оновлено/призначено | `on_event` |
| `readAllMessages` | `{chatId, userId}` | `on_event` |
| `scheduledMessageCreated` / `scheduledMessageUpdated` | зміни запланованих | `on_event` |
| `updateMessage`, `pinMessage`, `unpinMessage` | echo дій інших сесій | `on_event` |

Відправник зазвичай **не** отримує власні дії назад як подію (тільки ack) — для цього потрібна друга сесія.

---

## 14. Моделі даних

Усі моделі — `@dataclass` з `from_dict(...)` і полем `raw` (оригінальний JSON). Експортуються з `uspacy_chat`.

`Chat`, `Message`, `Attachment`, `ForwardRef`, `CurrentUser`, `Reaction` — базові. Додано: `User`, `Note`, `ScheduledMessage`, `QuickReply`, `MentionGroup`, `UserSettings`, `SearchResults`. `Chat` тепер має `assigned` і `general_settings`.

---

## 15. Не реалізовано / відомі прогалини

- **«Позначити як спам та завершити»** (зовнішні чати) — не виконувалось, бо дія незворотна на реальних даних; подію не захоплено.
- **Згадка групи згадок / відділу** в тексті повідомлення — формат розмітки не захоплено (перевірено лише згадку співробітника).
- **Віджети «Чат на сайт»** (`GET /messenger/v1/widgets?limit=`) і **«Журнал звернень»** — не досліджувались; це налаштування/звіти, а не дії в чаті.
- **Аватар групи** — завантаження зображення (`pictureUrl`) не відтворено; `update_chat(picture_url=...)` приймає лише готовий URL.
- **Вкладки «Загальне» та «Історія»** панелі деталей чату — у UI «Скоро».
- **Звуки/mute у Firestore:** веб-клієнт додатково слухає Firestore для UI-стану; пакет його не використовує.
- **Сповіщення:** див. прогалини наприкінці [розділу 16](#16-сповіщення).

---

## 16. Сповіщення

Сервіс `/notifications/v1` збирає сповіщення від **різних сервісів** (tasks, crm, news_feed, activities, automations/processes, u-approval, users, messenger) в один потік для дзвіночка в шапці порталу. Окремо від чату: власний REST, власний сокет.

### REST

| Метод | Шлях | Python |
|---|---|---|
| GET | `/notifications/v1/notifications` | `list_notifications(unread_only=, service=)` |
| POST | `/notifications/v1/notifications/mark-as-read` | `mark_notification_read(n)`, `mark_notifications_read(ns)`, `mark_all_notifications_read()` |
| GET | `/notifications/v1/settings` | `get_notification_settings()` |
| POST | `/notifications/v1/settings` | `update_notification_settings(cells)`, `set_notification_setting(...)` |
| POST | `/notifications/v1/push-notifications/web` | `register_web_push(endpoint, p256dh, auth)` |

**Список.** Повертається масив **усіх** сповіщень користувача, найновіші першими. Сервер ігнорує будь-які параметри (`limit`, `list`, `page`, `offset`, `read`, `service`, `before`, `lastTimestamp` — перевірено, відповідь завжди та сама), тому `unread_only` і `service` у пакеті фільтрують на клієнті. Окремих ендпоінтів лічильника, видалення, отримання за id чи «позначити непрочитаним» немає (404).

**Сповіщення:**

```json
{
  "id": "361e3118-…", "recipient": 1, "createdAt": 1797418055702,
  "topic": "custom", "type": "workers", "env": "production",
  "read": false, "metadata": [],
  "data": {
    "service": "automations", "action": "create", "show": true,
    "user_id": 1, "domain": "stage5.staging.uspacy.tech",
    "timestamp": "2026-12-16T10:47:35.702Z", "root_parent": null,
    "entity": {"id": 25, "entity_type": "workers", "entity_id": 25,
               "title": "notifications.automations.automation.activated|оплата одразу",
               "description": "notifications.automations.source.tariff"}
  }
}
```

- `createdAt` (мс) — **ключ**, яким сповіщення адресуються в `mark-as-read`; `id` — UUID.
- `recipient` — внутрішній `User.id` (не `authUserId`). `data.user_id` — хто ініціював дію.
- `data.service` — сервіс-джерело; може мати суфікс після `-` (`crm-…`), а стрічка новин приходить як `news_feed`. `Notification.service` повертає нормалізоване ім'я (`newsfeed`, `crm`, `tasks`, …).
- `data.show == false` — технічні сповіщення, які веб-клієнт не показує (напр. `service: "users"`, `type: "user_status"` — зміна онлайн-статусу).
- **Текст** формує клієнт: для автоматизацій `entity.title`/`description` — це i18n-ключ і параметр через `|` (`notifications.automations.automation.activated|оплата одразу` → «Умовну дію «оплата одразу» активовано», `…source.tariff` → «Джерело: обмеження тарифу»). Сервер готового тексту не віддає.
- **Згадка** (вкладка «Згадки»): у `data.entity.mentioned.users` є `User.id` поточного користувача → `Notification.mentions(user_id)`. Вкладки «Усі / Непрочитані / Згадки» — суто клієнтські фільтри.
- Відомі значення `data.action`: `create`, `update`, `delete`, `updateStage`; `topic` у зібраних даних завжди `custom`. На stage5 були лише сповіщення сервісу `automations` (типи `workers`, `workflows`); форму `data.entity` для tasks/crm/newsfeed/activities виведено з коду фронтенда (посилання на сутність, `table_name`, `root_parent`, `mentioned`), а не з живих прикладів.

**Прочитання.** `POST /mark-as-read`, тіло:

```json
{"filter": [{"createdAt": 1797418055702}, {"createdAt": 1797411332482}], "notificationId": "361e3118-…"}
```

`filter` — **обов'язковий** непорожній масив (інакше 400 `filter should not be empty`); `notificationId` — необов'язковий, веб-клієнт шле його лише при кліку на одне сповіщення. «Позначити всі» = `filter` з `createdAt` усіх непрочитаних, без `notificationId`. Відповідь — 201 без тіла. Дія ідемпотентна.

### Налаштування (що і куди сповіщати)

Матриця **сервіс × канал → сутність → дія → bool**.

```json
{"service": "tasks", "recipient_type": "email", "value": true,
 "entities": [{"entity": "task", "value": true,
               "actions": [{"action": "create", "value": true},
                           {"action": "comment.mentioned.create", "value": true}, …]}]}
```

- Сервіси: `tasks`, `crm`, `news_feed`, `activities`, `messenger`. Для `crm` кожна сутність портала (лідів, угод, смарт-об'єктів…) — окремий `entity`.
- Канали (`recipient_type`): `portal` (дзвіночок), `web` (браузер), `desktop`, `mobile`, `email`. Комірка `(service, recipient_type)` унікальна.
- Дії залежать від сутності: `create`, `update`, `delete`, `updateStage`, `remind`, `comment.create|update|delete`, `comment.mentioned.create|update`.
- `messenger/portal` має `disabled: true` — користувач не може його змінити.
- `POST /settings` приймає `{"settings": [комірки…]}` і **оновлює лише передані комірки** (за `service`+`recipient_type`), повертаючи повні налаштування; оновлена комірка в списку переміщується (порядок не гарантовано). Перевірено: зміна однієї дії й повернення дає ідентичний стан. `PUT`/`PATCH` дають 404. Прапорці `value` на рівні комірки/сутності/дії незалежні: перемикання дії не змінює батьківські `value`; чи каскадує сервер самостійно — не з'ясовано, тому `set_notification_setting` змінює рівно один прапорець.
- UI-сторінка налаштувань (`/profile/<id>?tab=notificationsSettingsTab`) на момент перевірки показувала лише вкладки каналів без перемикачів, тож формат зібрано з REST, а не з UI.

### Web Push

`POST /push-notifications/web` реєструє підписку браузера, тіло — те, що повертає `PushManager.subscribe().toJSON()`: `{endpoint, expirationTime, keys:{p256dh, auth}}` → 201 `true`. Веб-клієнт викликає це при кожному завантаженні порталу. Захоплено з UI; **живим викликом пакета не перевірялось**, щоб не плодити фіктивні підписки.

### Realtime

Окремий Socket.IO-сервер: `wss://sns.<domain>/notifications-websocket/`, токен — `auth={"token": jwt}`. Хост виводиться з порталу заміною першого лейбла на `sns` (`stage5.staging.uspacy.tech` → `sns.staging.uspacy.tech`, `acme.uspacy.eu` → `sns.uspacy.eu`); перевизначається параметром `notifications_url=`. Сокет обслуговує й дублює події для чатів (`createMessage`, `muteChat`, … — це ті самі події, що й на messenger-сокеті).

| Подія | Payload | Python |
|---|---|---|
| `pushNotification` | об'єкт сповіщення (див. вище) | `on_notification(cb)` |
| `onReadNotifications` | `"<notificationId>"` або `null` (= прочитано все) | `on_notifications_read(cb)` |
| `publish` | службові розсилки сервісів (напр. `service:"users"`, `type:"user_status"`) | `on_notification_event("publish", cb)` |
| `pushNotificationDesktopApp` | варіант для десктоп-застосунку | `on_notification_event(...)` |

Веб-клієнт, судячи з пошуку по його коду, нічого не emit-ить у цей сокет: `subscribe`/`publish` там — імена вхідних подій. Рядки `publish` і `pushNotificationDesktopApp` у таблиці виведено з коду фронтенда, живцем не спостерігались. `onReadNotifications` приходить усім сесіям користувача, зокрема тій, що викликала `mark-as-read` — на цьому перевірено живий прийом.

```python
client.connect_notifications()            # окремо від connect()
client.on_notification(lambda n: print(n.service, n.entity.get("title")))
client.on_notifications_read(lambda nid: print("read:", nid or "all"))
```

### Не реалізовано / не перевірено

- Подію `pushNotification` живцем не спостерігав (її породжує дія іншого користувача чи сервісу; провокувати її змінами чужих автоматизацій/завдань не став). Форма payload — та сама, що в `GET /notifications`, за кодом фронтенда.
- Сповіщення сервісів, крім `automations`, на stage5 відсутні — приклади `data` для tasks/crm/newsfeed/activities не зібрано.
- Чи є нумерація сторінок на великих обсягах (список віддає все одразу) — не досліджувалось.
- Кеш/ліміт кількості сповіщень на сервері — невідомі.
