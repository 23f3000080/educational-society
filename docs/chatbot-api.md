# EduAssist chatbot API

The chatbot uses the existing course, bootcamp, enrollment, test, and support records. General questions work without login. Personal learning data and support-ticket creation require an authenticated user. Guest conversations use a signed session token; the database stores only its keyed hash.

## Public endpoints

### `GET /api/chatbot/bootstrap`

Returns assistant metadata, page-aware suggestions, and (for guests) a signed guest session token. Send the token on later chatbot requests in `X-Chatbot-Guest-Session`.

### `POST /api/chatbot/message`

Request:

```json
{
  "message": "Python Programming ki fees kitni hai?",
  "conversation_id": "optional-existing-conversation-uuid",
  "page_context": "course_catalog"
}
```

`message` must be a non-empty string and cannot exceed `CHATBOT_MAX_MESSAGE_LENGTH` (default 4,000 characters). A new server-side conversation is created when a valid guest or authenticated identity is present and `conversation_id` is omitted. Existing conversation IDs are ownership checked. The response includes `answer`, `sources`, `components`, `llm`, `intent`, `language`, and, for saved chats, `conversation_id` and `message_id`. Structured components currently include course/bootcamp cards, a consent-based lead form, and an explicit support-ticket confirmation action.

### `POST /api/chatbot/message/stream`

Accepts the same request shape and emits Server-Sent Events with `data: <JSON>` lines:

```json
{"type":"delta","content":"Answer text"}
{"type":"done","response":{"answer":"Answer text","conversation_id":"...","message_id":12}}
```

The final `done.response` is the authoritative saved response. Errors before streaming starts use the normal JSON error response.

### `GET /api/chatbot/conversations`

Returns up to 30 recent conversations for the authenticated user or current guest; `limit` can be set from 1 to 50.

### `GET|DELETE /api/chatbot/conversations/<conversation_id>`

Returns a conversation with up to 100 recent messages, or deletes it. A caller can access only their own conversations.

### `POST /api/chatbot/feedback`

Submit `{ "message_id": 12, "rating": "positive" }` or `"negative"` for an assistant response owned by the caller. Optional comments are limited to 500 characters.

### `POST /api/chatbot/leads`

Requires an owned conversation and explicit `marketing_consent: true`, plus `full_name` and a valid `email`. A lead can be submitted once per email and conversation.

### `POST /api/chatbot/events`

Records allow-listed UI events (`course_card_click`, `bootcamp_cta_click`, or `lead_capture_opened`) for an owned conversation. Only a small resource identifier is retained from event metadata.

### `POST /api/chatbot/conversations/<conversation_id>/actions/confirm`

Requires login and an explicit `action_id` with `confirmed: true|false`. This confirms or cancels a pending support-ticket action. The action expires after 10 minutes; no ticket is created before confirmation.

## Admin endpoints

All `/api/admin/chatbot/*` endpoints require a bearer token for an admin.

- `GET /api/admin/chatbot/analytics?days=30` returns counts, observed provider token totals, daily messages, top intents, and conversion events. Token counts are not a monetary cost estimate.
- `GET|POST /api/admin/chatbot/knowledge` lists or creates knowledge documents.
- `PUT|DELETE /api/admin/chatbot/knowledge/<id>` updates or archives a document. Public retrieval includes only documents marked both active and public.
- `GET /api/admin/chatbot/leads` lists consented admissions leads.

## Errors and privacy

Invalid JSON/object bodies, missing or oversized messages, malformed parameters, and invalid form values return 4xx responses. Daily usage is limited per UTC day (guest default 20, signed-in user default 50). Personal-data requests from guests receive a login prompt. Requests for platform secrets or private information about other students are refused without calling the model provider. Legitimate educational SQL, database, schema, and JWT questions are not blocked by keyword alone.

## Configuration and deployment

Configure `MISTRAL_API_KEY`, `MISTRAL_BASE_URL`, and `MISTRAL_MODEL` (or the existing `LLM_*` aliases). `CHATBOT_REQUEST_TIMEOUT`, `CHATBOT_MAX_RESPONSE_TOKENS`, `CHATBOT_MAX_MESSAGE_LENGTH`, `CHATBOT_MAX_CONTEXT_TOKENS`, daily quotas, and conversation retention are active. Context sizing is bounded using a character approximation rather than a provider tokenizer. `CHATBOT_CODING_TUTOR_ENABLED`, `CHATBOT_MAX_TOOL_ITERATIONS`, and embedding settings are reserved; retrieval is currently lexical, not vector/semantic.

Apply database changes before deployment with:

```sh
cd backend
flask --app app:create_app db upgrade
```

The application currently calls `db.create_all()` during startup. The EduAssist migration is idempotent for tables and indexes already created by that startup path; do not treat automatic table creation as a substitute for running and tracking migrations.
