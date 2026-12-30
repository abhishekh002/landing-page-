"""Offline checks for the public chat endpoint. No network or real API key."""

import os
import unittest
from unittest.mock import patch

import agent
from app import app


class ChatTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        env = patch.dict(os.environ, {"GOOGLE_API_KEY": "test-only-placeholder"}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        sdk = patch.object(agent.genai, "Client")
        self.sdk = sdk.start()
        self.addCleanup(sdk.stop)
        self.generate = self.sdk.return_value.__enter__.return_value.models.generate_content
        self.generate.return_value.text = "  Try Student Space.  "

    def send(self, message="How can I check attendance?", **kwargs):
        return self.client.post("/api/chat", json={"message": message, **kwargs})

    def test_server_only_key_and_original_contract(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertNotIn(b"test-only-placeholder", page.data)
        reply = self.send()
        self.assertEqual(reply.json, {"response": "Try Student Space."})
        self.assertEqual(self.sdk.call_args.kwargs["api_key"], "test-only-placeholder")
        self.assertEqual(self.generate.call_args.kwargs["model"], agent.MODEL)

    def test_private_help_key_takes_precedence_without_reaching_browser(self):
        os.environ["NEXUS_HELP_API_KEY"] = "test-only-help"
        self.assertNotIn(b"test-only-help", self.client.get("/").data)
        result = self.send()
        self.assertEqual(result.status_code, 200)
        self.assertNotIn(b"test-only-help", result.data)
        self.assertEqual(self.sdk.call_args.kwargs["api_key"], "test-only-help")

    def test_history_is_scoped_to_one_request(self):
        history = [{"question": "How do I join?", "answer": "Open the app."}]
        self.assertEqual(self.send("Where?", history=history).status_code, 200)
        turns = self.generate.call_args.kwargs["contents"]
        self.assertEqual([turn.role for turn in turns], ["user", "model", "user"])
        self.assertEqual(turns[-1].parts[0].text, "Where?")
        self.send("New visitor")
        self.assertEqual(len(self.generate.call_args.kwargs["contents"]), 1)

    def test_invalid_messages_and_history_do_not_call_model(self):
        for value in (" ", 42, {}, "x" * 1001):
            self.assertEqual(self.send(value).status_code, 400)
        for value in ("text", [None], [{}], [{"question": [], "answer": "x"}], [{}] * 5):
            self.assertEqual(self.send(history=value).status_code, 400)
        self.assertEqual(self.client.post("/api/chat", json=[1]).status_code, 400)
        self.sdk.assert_not_called()

    def test_missing_key_does_not_break_homepage(self):
        os.environ.pop("GOOGLE_API_KEY")
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.send().status_code, 503)
        self.sdk.assert_not_called()

    def test_provider_errors_are_private(self):
        for code, expected in ((401, 503), (429, 429), (500, 503)):
            error = RuntimeError("private upstream detail")
            error.code = code
            self.generate.side_effect = error
            with self.assertLogs(app.logger, level="WARNING") as logs:
                result = self.send()
            self.assertEqual(result.status_code, expected)
            self.assertNotIn(b"private upstream detail", result.data)
            self.assertNotIn("private upstream detail", " ".join(logs.output))

    def test_empty_answer(self):
        self.generate.return_value.text = "  "
        self.assertEqual(self.send().status_code, 503)


if __name__ == "__main__":
    unittest.main()
