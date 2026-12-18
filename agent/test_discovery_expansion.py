import json
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import patch

from radar import parse, scan, alert_signal, PARSER_VERSION
from update import normalize, alive, utc
from travel_sources import FEEDS

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 18, tzinfo=timezone.utc)
TEST_SOURCE = ("Camping de prueba", "https://example.invalid/feed")
PAYLOAD = b"""<rss><channel><item><title>Promo de Navidad hasta -28%</title><link>https://example.invalid/navidad</link><pubDate>Thu, 10 Dec 2026 10:00:00 GMT</pubDate></item></channel></rss>"""


class DiscoveryExpansion(unittest.TestCase):
    def test_promo_detected_without_inventing_price(self):
        rows = list(parse(PAYLOAD, TEST_SOURCE, NOW).values())
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "pendiente_de_verificar")
        self.assertNotIn("price", rows[0])
        self.assertNotIn("capacity", rows[0])

    def test_parser_upgrade_refetches_and_respects_validators_after(self):
        with tempfile.TemporaryDirectory() as d, patch("radar.SOURCES", {"one": TEST_SOURCE}):
            path = Path(d) / "radar.json"
            path.write_text(json.dumps({"version": 1, "sources": {"one": {"validators": {"ETag": "old"}}}, "discoveries": []}))
            calls = []
            def fetcher(url, validators):
                calls.append(validators)
                return (PAYLOAD, {"ETag": "new"}) if not validators else (None, validators)
            first = scan(path, NOW, fetcher)
            second = scan(path, NOW, fetcher)
            self.assertEqual(calls, [{}, {"ETag": "new"}])
            self.assertEqual(first, second)
            self.assertEqual(first["parserVersion"], PARSER_VERSION)
            self.assertEqual(len(first["discoveries"]), 1)

    def test_failed_upgrade_does_not_restore_stale_validators(self):
        with tempfile.TemporaryDirectory() as d, patch("radar.SOURCES", {"one": TEST_SOURCE}):
            path = Path(d) / "radar.json"
            path.write_text(json.dumps({"version": 1, "sources": {"one": {"validators": {"ETag": "old"}}}, "discoveries": []}))
            def failure(url, validators):
                self.assertEqual(validators, {})
                raise TimeoutError()
            first = scan(path, NOW, failure)
            self.assertEqual(first["sources"]["one"]["validators"], {})
            def success(url, validators):
                self.assertEqual(validators, {})
                return PAYLOAD, {"ETag": "new"}
            self.assertEqual(len(scan(path, NOW, success)["discoveries"]), 1)

    def test_second_official_asturias_feed_is_distinct(self):
        label, url, region = FEEDS["turismo-asturias-escapadas"]
        self.assertNotEqual(url, FEEDS["turismo-asturias"][1])
        self.assertEqual(region, "Asturias")
        self.assertEqual(alert_signal("10 % de descuento en hoteles", label)["region"], "Asturias")

    def test_verified_christmas_offer_expires_and_has_no_invented_price(self):
        catalog = json.loads((ROOT / "agent/curated.json").read_text())
        row = next(x for x in catalog["offers"] if x["id"] == "la-pineda-navidad-2027")
        offer = normalize(row)
        self.assertTrue(alive(offer, utc("2026-12-25T22:59:59Z")))
        self.assertFalse(alive(offer, utc("2026-12-25T23:00:00Z")))
        self.assertEqual(offer["capacity"], 5)
        self.assertNotIn("price", offer)
        self.assertFalse(offer["familyDiscount"])
