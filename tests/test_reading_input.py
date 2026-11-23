import os
import unittest
from unittest.mock import Mock, patch

from app import MAX_QUESTION_LENGTH, app


class ReadingInputTests(unittest.TestCase):
    def setUp(self):
        analytics = patch.dict(os.environ, {"ORACLE_ANALYTICS_ENABLED": "0"})
        analytics.start()
        self.addCleanup(analytics.stop)
        self.client = app.test_client()

    def test_invalid_questions_never_reach_the_reading_provider(self):
        with patch("app.get_oracle") as provider:
            for path in ("/chat", "/chat/stream"):
                for body in (["not an object"], {"message": 42}, {"message": "x" * (MAX_QUESTION_LENGTH + 1)}):
                    with self.subTest(path=path, body_type=type(body).__name__):
                        response = self.client.post(path, json=body)
                        self.assertEqual(response.status_code, 400)
                        self.assertTrue(response.json["error"])
            provider.assert_not_called()

    def test_optional_and_boundary_questions_are_accepted(self):
        provider = Mock()
        provider.tarot_response_structured.return_value = {
            "text": "Fixture reading", "cards": [], "positions": [], "spread_type": "3-card"
        }
        provider.prepare_tarot_reading.return_value = {
            "cards": [], "positions": [], "spread_type": "3-card", "prompt": "fixture"
        }
        provider.stream_chat.side_effect = lambda *args, **kwargs: iter(["Fixture reading"])
        with patch("app.get_oracle", return_value=provider):
            for path in ("/chat", "/chat/stream"):
                for question in ({}, {"message": "x" * MAX_QUESTION_LENGTH}):
                    with self.subTest(path=path, has_question=bool(question)):
                        response = self.client.post(path, json={"mode": "tarot", **question})
                        self.assertEqual(response.status_code, 200)
                        self.assertIn(b"Fixture reading", response.data)
