import re
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from radar import fetch

URL = "https://example.invalid/rss"
WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/ofertas.yml"


class RetryTests(unittest.TestCase):
    @patch("radar.time.sleep")
    @patch("radar.build_opener")
    def test_timeout_then_reset_then_success(self, opener, sleep):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = b"<rss/>"
        response.headers = {"ETag": "abc"}
        opener.return_value.open.side_effect = [TimeoutError(), ConnectionResetError(), response]
        self.assertEqual(fetch(URL, {}), (b"<rss/>", {"ETag": "abc"}))
        self.assertEqual(opener.return_value.open.call_count, 3)
        self.assertEqual([x.args[0] for x in sleep.call_args_list], [1, 2])

    @patch("radar.time.sleep")
    @patch("radar.build_opener")
    def test_http_429_is_not_retried(self, opener, sleep):
        opener.return_value.open.side_effect = HTTPError(URL, 429, "Too many requests", {}, None)
        with self.assertRaises(HTTPError):
            fetch(URL, {})
        self.assertEqual(opener.return_value.open.call_count, 1)
        sleep.assert_not_called()

    @patch("radar.time.sleep")
    @patch("radar.build_opener")
    def test_permanent_timeout_is_bounded(self, opener, sleep):
        opener.return_value.open.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            fetch(URL, {})
        self.assertEqual(opener.return_value.open.call_count, 3)

    @patch("radar.time.sleep")
    @patch("radar.build_opener")
    def test_304_preserves_validators(self, opener, sleep):
        opener.return_value.open.side_effect = HTTPError(URL, 304, "Not modified", {}, None)
        self.assertEqual(fetch(URL, {"ETag": "abc"}), (None, {"ETag": "abc"}))
        sleep.assert_not_called()


class WorkflowRegressionTests(unittest.TestCase):
    def test_search_is_not_gated_by_telegram(self):
        workflow = WORKFLOW.read_text()
        search = workflow.split("      - name: Descargar repositorio", 1)[1].split(
            "      - name: Comprobar si ya se intentó", 1)[0]
        self.assertIn("python3 agent/update.py", search)
        self.assertIn("git push", search)
        self.assertNotIn("steps.franja", search)
        self.assertNotIn("        if:", search)

    def test_report_is_still_deduplicated(self):
        workflow = WORKFLOW.read_text()
        self.assertIn("cron: '4,14,24,34,44,54 * * * *'", workflow)
        self.assertIn("10#$hora / 6", workflow)
        marker = workflow.index("      - name: Registrar intento antes de enviar")
        report = workflow.index("      - name: Enviar informe de la franja")
        self.assertLess(marker, report)
        self.assertIn("steps.franja.outputs.nombre != ''", workflow[marker:report])
        self.assertIn("steps.franja.outputs.nombre != ''", workflow[report:])
