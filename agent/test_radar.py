import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from radar import parse, scan

NOW = datetime(2026, 12, 9, tzinfo=timezone.utc)
TEST_SOURCE = ("Asociación", "https://source.example/feed")
PAYLOAD = b'''<rss version="2.0"><channel>
<item><title>10% de descuento en camping</title><link>https://source.example/oferta</link><pubDate>Tue, 08 Dec 2026 10:00:00 GMT</pubDate></item>
<item><title>Descuento antiguo</title><link>https://source.example/pasada</link><pubDate>Mon, 01 Jan 2024 10:00:00 GMT</pubDate></item>
<item><title>Oferta en web externa</title><link>https://other.example/error</link><pubDate>Tue, 08 Dec 2026 10:00:00 GMT</pubDate></item>
<item><title>Una nota institucional</title><link>https://source.example/noticia</link><pubDate>Tue, 08 Dec 2026 10:00:00 GMT</pubDate></item>
</channel></rss>'''


class RadarTests(unittest.TestCase):
    def test_only_recent_possible_deals(self):
        found = list(parse(PAYLOAD, TEST_SOURCE, NOW).values())
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["status"], "pendiente_de_verificar")
        self.assertNotIn("price", found[0])

    def test_rejects_doctype(self):
        with self.assertRaises(ValueError):
            parse(b'<!DOCTYPE surprise>'+PAYLOAD, TEST_SOURCE, NOW)

    def test_304_does_not_change_archive(self):
        with tempfile.TemporaryDirectory() as d, patch("radar.SOURCES", {"one": TEST_SOURCE}):
            path = Path(d) / "radar.json"
            ts = {"ETag": "abc"}
            first = scan(path, NOW, lambda u,v: (PAYLOAD,ts))
            second = scan(path, NOW, lambda u,v: (None,v))
            self.assertEqual(first, second)
            self.assertEqual(1, len(second["discoveries"]))

    def test_alert_does_not_infer_camping_capacity(self):
        from radar import alert_signal
        self.assertIsNone(alert_signal("20 % de descuento en camping y ocio", "Hirukide"))
        self.assertIsNone(alert_signal("20 % de descuento en cine: entradas agotadas", "Hirukide"))
        self.assertEqual(alert_signal("20 % de descuento en hoteles para socios en salou", "Hirukide"),
                         {"category":"hotel","region":"Cataluña","province":"Tarragona","familyDiscount":True})

    def test_alert_requires_matching_private_filters(self):
        from radar_notify import select
        f = {"region":"Cataluña","province":"Tarragona","category":"hotel","familyOnly":True,
             "query":"","priorityRegion":"","priorityProvince":""}
        signal = {"region":"Cataluña","province":"Tarragona","category":"hotel","familyDiscount":True}
        row = {"source":"Hirukide","title":"Descuento de hotel","signal":signal}
        self.assertEqual(select([row], f), [row])
        f["province"] = "Girona"
        self.assertEqual(select([row], f), [])
        self.assertEqual(select([row], None), [])

    def test_camping_alert_requires_explicit_lodging_occupancy_and_stars(self):
        from radar import camping_signal
        reg = {"province":"Tarragona","stars":3}
        self.assertIsNone(camping_signal("20 % de descuento en parcelas para 5 personas", reg))
        self.assertIsNone(camping_signal("20 % de descuento en bungalows", reg))
        self.assertIsNone(camping_signal("20 % de descuento en bungalow equipado para 5 plazas", {"province":"Tarragona","stars":None}))
        self.assertEqual(camping_signal("20 % de descuento en bungalow equipado para 5 plazas", reg),
                         {"category":"camping","region":"Cataluña","province":"Tarragona",
                          "capacity":5,"stars":3,"familyDiscount":False})
