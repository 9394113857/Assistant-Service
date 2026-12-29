import unittest
from datetime import datetime, timedelta
from unittest.mock import Mock, patch
from uuid import uuid4

from app import create_app
from app.extensions import db
from app.models.chat_message import ChatMessage
from app.models.chat_session import ChatSession
from app.models.guest_conversation_owner import GuestConversationOwner
from app.services.guest_conversation_tokens import issue_guest_conversation_token, resolve_guest_conversation_owner


class ConversationHistoryTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(testing=True)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def make_guest_session(self, owner_id=None, title="Gaming laptop search", archived_at=None):
        session = ChatSession(
            user_id=None,
            guest_owner_id=owner_id,
            conversation_id=str(uuid4()),
            title=title,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
            archived_at=archived_at,
        )
        db.session.add(session)
        db.session.flush()
        db.session.add_all([
            ChatMessage(session_id=session.id, role="user", message="I need a gaming laptop"),
            ChatMessage(session_id=session.id, role="assistant", message="What is your budget?"),
        ])
        db.session.commit()
        return session

    def guest_token(self):
        token, owner = issue_guest_conversation_token()
        return token, owner

    def test_guest_token_is_hashed_and_resolves_until_expiry_or_revocation(self):
        token, owner = self.guest_token()
        self.assertNotEqual(owner.token_hash, token)
        self.assertEqual(resolve_guest_conversation_owner(token).id, owner.id)
        owner.expires_at = datetime.utcnow() - timedelta(seconds=1)
        db.session.commit()
        self.assertIsNone(resolve_guest_conversation_owner(token))

        owner.expires_at = datetime.utcnow() + timedelta(days=1)
        owner.revoked_at = datetime.utcnow()
        db.session.commit()
        self.assertIsNone(resolve_guest_conversation_owner(token))

    def test_guest_history_requires_credential_and_hides_legacy_sessions(self):
        token, owner = self.guest_token()
        owned = self.make_guest_session(owner.id)
        self.make_guest_session(None, "Legacy guest conversation")

        denied = self.client.get("/api/v1/assistant/conversations")
        self.assertEqual(denied.status_code, 401)

        response = self.client.get(
            "/api/v1/assistant/conversations",
            headers={"X-Guest-Conversation-Token": token},
        )
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(len(payload["conversations"]), 1)
        self.assertEqual(payload["conversations"][0]["conversation_id"], owned.conversation_id)
        self.assertEqual(payload["conversations"][0]["message_count"], 2)

    def test_conversation_cursor_is_stable_when_timestamps_match(self):
        token, owner = self.guest_token()
        timestamp = datetime.utcnow()
        sessions = [
            ChatSession(
                user_id=None,
                guest_owner_id=owner.id,
                conversation_id=str(uuid4()),
                title=f"Conversation {index}",
                created_at=timestamp,
                updated_at=timestamp,
            )
            for index in range(3)
        ]
        db.session.add_all(sessions)
        db.session.commit()

        from app.services.conversation_history import list_conversations
        first, cursor, has_more = list_conversations(
            guest_owner_id=owner.id, limit=2
        )
        second, next_cursor, has_more_after = list_conversations(
            guest_owner_id=owner.id, limit=2, cursor=cursor
        )
        first_ids = {row["conversation_id"] for row in first}
        second_ids = {row["conversation_id"] for row in second}

        self.assertTrue(has_more)
        self.assertFalse(has_more_after)
        self.assertIsNone(next_cursor)
        self.assertEqual(len(first), 2)
        self.assertEqual(len(second), 1)
        self.assertFalse(first_ids.intersection(second_ids))

    def test_guest_owner_cannot_read_or_mutate_another_owners_conversation(self):
        token_a, owner_a = self.guest_token()
        token_b, _ = self.guest_token()
        session = self.make_guest_session(owner_a.id)
        headers = {"X-Guest-Conversation-Token": token_b}

        paths = [
            ("GET", f"/api/v1/assistant/conversations/{session.conversation_id}/messages"),
            ("PATCH", f"/api/v1/assistant/conversations/{session.conversation_id}"),
            ("POST", f"/api/v1/assistant/conversations/{session.conversation_id}/archive"),
            ("POST", f"/api/v1/assistant/conversations/{session.conversation_id}/restore"),
            ("DELETE", f"/api/v1/assistant/conversations/{session.conversation_id}"),
        ]
        for method, path in paths:
            response = self.client.open(path, method=method, headers=headers, json={"title": "Stolen"})
            self.assertEqual(response.status_code, 404, (method, path))

        self.assertIsNotNone(resolve_guest_conversation_owner(token_a))
        self.assertIsNone(session.deleted_at)

    def test_guest_can_read_rename_archive_restore_and_soft_delete(self):
        token, owner = self.guest_token()
        session = self.make_guest_session(owner.id)
        headers = {"X-Guest-Conversation-Token": token}
        base = f"/api/v1/assistant/conversations/{session.conversation_id}"

        messages = self.client.get(base + "/messages", headers=headers)
        self.assertEqual(messages.status_code, 200)
        self.assertEqual([item["role"] for item in messages.get_json()["messages"]], ["user", "assistant"])

        renamed = self.client.patch(base, headers=headers, json={"title": "My gaming laptop"})
        self.assertEqual(renamed.status_code, 200)
        self.assertEqual(renamed.get_json()["title"], "My gaming laptop")

        archived = self.client.post(base + "/archive", headers=headers)
        self.assertTrue(archived.get_json()["archived"])
        restored = self.client.post(base + "/restore", headers=headers)
        self.assertFalse(restored.get_json()["archived"])

        deleted = self.client.delete(base, headers=headers)
        self.assertTrue(deleted.get_json()["deleted"])
        self.assertEqual(self.client.get(base + "/messages", headers=headers).status_code, 404)

    def test_invalid_cursor_and_page_size_are_rejected(self):
        token, _ = self.guest_token()
        headers = {"X-Guest-Conversation-Token": token}
        self.assertEqual(self.client.get("/api/v1/assistant/conversations?limit=500", headers=headers).status_code, 400)
        self.assertEqual(self.client.get("/api/v1/assistant/conversations?cursor=not-valid", headers=headers).status_code, 400)


    @patch("app.routes.assistant_routes.requests.get")
    def test_authenticated_customer_can_list_only_own_conversations(self, auth_profile):
        from app.models.chat_session import ChatSession

        auth_profile.return_value = Mock(status_code=200)
        auth_profile.return_value.json.return_value = {"role": "user"}
        owned = ChatSession(
            user_id=123, conversation_id=str(uuid4()), title="My account chat",
            created_at=datetime.utcnow(), updated_at=datetime.utcnow(),
        )
        other = ChatSession(
            user_id=456, conversation_id=str(uuid4()), title="Other account chat",
            created_at=datetime.utcnow(), updated_at=datetime.utcnow(),
        )
        db.session.add_all([owned, other])
        db.session.commit()

        with self.app.app_context():
            from flask_jwt_extended import create_access_token
            token = create_access_token(identity="123")
        response = self.client.get(
            "/api/v1/assistant/conversations",
            headers={"Authorization": "Bearer " + token},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row["conversation_id"] for row in response.get_json()["conversations"]],
            [owned.conversation_id],
        )

    @patch("app.routes.assistant_routes.requests.get")
    def test_non_customer_account_cannot_access_customer_history(self, auth_profile):
        auth_profile.return_value = Mock(status_code=200)
        auth_profile.return_value.json.return_value = {"role": "admin"}
        with self.app.app_context():
            from flask_jwt_extended import create_access_token
            token = create_access_token(identity="123")
        response = self.client.get(
            "/api/v1/assistant/conversations",
            headers={"Authorization": "Bearer " + token},
        )
        self.assertEqual(response.status_code, 403)

    def test_guest_owner_endpoint_returns_one_time_credential(self):
        response = self.client.post("/api/v1/assistant/guest-owner")
        self.assertEqual(response.status_code, 201)
        token = response.get_json()["guest_token"]
        self.assertTrue(resolve_guest_conversation_owner(token))


if __name__ == "__main__":
    unittest.main()
