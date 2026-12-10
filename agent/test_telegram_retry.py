import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import telegram_report as telegram


def rate_limit(seconds):
    return HTTPError(
        "https://api.telegram.org", 429, "Too Many Requests", {},
        io.BytesIO(json.dumps({"parameters": {"retry_after": seconds}}).encode()),
    )


class TelegramRetryTests(unittest.TestCase):
    @patch.object(telegram.time, "sleep")
    @patch.object(telegram.urllib.request, "urlopen")
    def test_explicit_rate_limit_retries_one_page(self, fetch, sleep):
        fetch.side_effect = [
            rate_limit(2),
            io.BytesIO(b'{"ok": true, "result": {"message_id": 7}}'),
        ]
        self.assertEqual(telegram.send("123:fake", "123", "example")["message_id"], 7)
        self.assertEqual(fetch.call_count, 2)
        sleep.assert_called_once_with(3)

    @patch.object(telegram.time, "sleep")
    @patch.object(telegram.urllib.request, "urlopen")
    def test_second_rate_limit_stops(self, fetch, sleep):
        fetch.side_effect = [rate_limit(1), rate_limit(1)]
        with self.assertRaises(telegram.ReportError):
            telegram.send("123:fake", "123", "example")
        self.assertEqual(fetch.call_count, 2)
        sleep.assert_called_once()

    @patch.object(telegram.time, "sleep")
    @patch.object(telegram.urllib.request, "urlopen")
    def test_uncertain_timeout_does_not_repeat(self, fetch, sleep):
        fetch.side_effect = TimeoutError()
        with self.assertRaises(telegram.ReportError):
            telegram.send("123:fake", "123", "example")
        fetch.assert_called_once()
        sleep.assert_not_called()
