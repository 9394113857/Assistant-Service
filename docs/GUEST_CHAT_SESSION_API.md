# Guest chat session API contract

## Request

POST `/api/v1/assistant/chat`

Guest requests may include an opaque `guest_token` in the JSON body:

```json
{
  "message": "Hello",
  "guest_token": "a-browser-generated-url-safe-random-token"
}
```

The token must be 32–128 characters from the URL-safe alphabet `A-Z a-z 0-9 _ -`.
The frontend should generate it with a cryptographically secure random source and persist it per browser profile. Reuse it for subsequent guest chat turns. Rotate/clear it when the user explicitly starts a fresh guest conversation.

## Response

For guest requests, the response includes `guest_token`. If the request omitted a valid token, the backend issues a new opaque token and returns it. The client must persist that value and send it on the next guest request.

Authenticated requests continue to derive `user_id` only from the verified JWT. Any guest token supplied with an authenticated request is ignored.

## Storage and isolation

Only the SHA-256 digest is stored in `chat_sessions.guest_token_hash`. The raw token is returned to the same client and is never persisted in the database. Guest sessions are selected by the digest, while authenticated sessions retain the existing `user_id` lookup.

Legacy rows with `user_id IS NULL` and no token hash are not adopted or shared. Until the Angular client persists the returned token, older clients receive a fresh isolated guest session on each request; completing the Angular integration is required to retain guest context across turns.

## Migration

Alembic revision `c7a91d4e2b60` adds a nullable column and a partial unique index. It is additive and has a downgrade that removes only the new index and column. It has not been applied to any database.
