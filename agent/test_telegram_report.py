import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from telegram_report import pair, report, send, get_filters, PREFIX, ReportError, send_reports
import json

NOW = datetime(2026, 12, 8, 23, 30, tzinfo=timezone.utc)
AT = "2026-12-08T23:30:00Z"


class TelegramTests(unittest.TestCase):
    def catalogue(self, new=0, drops=0, providers=0, errors=()):
        return {"reports": {"lastRun": {"activeOffers": 7, "newOffers": new,
                "priceDrops": drops, "providersConfigured": providers,
                "providerErrors": list(errors), "at": AT}}, "events": []}

    def test_quiet_day_and_coverage(self):
        message = report(self.catalogue(), NOW)
        for part in ["09/12/2026", "Sin novedades detectadas", "no hay una fuente autorizada"]:
            self.assertIn(part, message)

    def test_failure_does_not_claim_no_novelties(self):
        msg = report({}, NOW, True)
        self.assertIn("No puedo confirmar", msg)
        self.assertNotIn("Sin novedades", msg)

    def test_recent_events_prioritise_bizkaia(self):
        data = self.catalogue(1, 1, 1, ["one"])
        data["events"] = [
            {"date": AT, "type": "price_drop", "title": "Bajada", "province": "Huesca", "percent": 12},
            {"date": AT, "type": "new", "title": "En Bizkaia", "province": "Bizkaia", "region": "Euskadi"},
            {"date": AT, "type": "price_drop", "title": "Pequeña", "province": "Bizkaia", "percent": 9},
            {"date": "antes", "type": "new", "title": "Oferta pasada", "province": "Bizkaia"},
        ]
        msg = report(data, NOW)
        self.assertLess(msg.index("En Bizkaia"), msg.index("-12 %: Bajada"))
        self.assertIn("revisión fue parcial", msg)
        self.assertNotIn("Pequeña", msg)
        self.assertNotIn("Oferta pasada", msg)

    def test_private_send_only(self):
        with patch("telegram_report.api") as api:
            send("unused", "123", "Hoy")
            self.assertEqual(api.call_args.args[2]["chat_id"], 123)
            with self.assertRaises(ReportError):
                send("unused", "-123", "Hoy")

    def test_pair_requires_one_exact_private_match(self):
        code = "c0dig0Aleatorio_paraPrueba"
        updates = [{"message": {"chat": {"type": kind, "id": chat}, "text": value}}
                   for kind, chat, value in [("private", 123, "/enlazar " + code),
                   ("private", 456, "/start"), ("group", -7, "/enlazar " + code)]]
        with patch("telegram_report.api", return_value=updates), patch("telegram_report.send") as sender:
            pair("secret", code)
            self.assertEqual(sender.call_args.args[:2], ("secret", "123"))
            with self.assertRaises(ReportError):
                pair("secret", code + "higher")
            sender.assert_called_once()

    def test_selected_filters_match_app(self):
        f = {"region": "País Vasco", "province": "", "query": "bungaló", "category": "camping",
             "familyOnly": True, "priorityRegion": "Euskadi", "priorityProvince": "Bizkaia"}
        data = self.catalogue(4, 0, 1)
        seed = {"title": "Alojamiento especial", "familyDiscount": True, "region": "Euskadi", "category": "camping"}
        data["offers"] = [dict(seed, id="a", description="Descuento en bungaló"), dict(seed, id="b"),
                          dict(seed, id="c", category="hotel"), dict(seed, id="d", region="Madrid")]
        data["events"] = [{"offerId": o["id"], "date": AT, "type": "new", "title": f"Oferta {o['id']}",
                           "province": "Bizkaia", "region": o["region"]} for o in data["offers"]]
        msg = report(data, NOW, filters=f)
        self.assertIn("Nuevas: 1", msg)
        self.assertIn("Oferta a", msg)
        self.assertNotIn("Oferta b", msg)

    def test_accept_only_users_own_pinned_filters(self):
        f = {"region": "", "province": "", "query": "", "category": "", "familyOnly": False,
             "priorityRegion": "", "priorityProvince": ""}
        pin = {"from": {"id": 123}, "text": PREFIX + json.dumps(f)}
        payload = {"id": 123, "type": "private", "pinned_message": pin}
        with patch("telegram_report.api", return_value=payload):
            self.assertEqual(get_filters("unused", "123"), f)
            pin["from"]["id"] = 456
            self.assertIsNone(get_filters("unused", "123"))

    def test_secondary_same_report_and_exact_username(self):
        with patch("telegram_report.send") as sender, patch(
            "telegram_report.api", return_value={"id": 456, "type": "private", "username": "Example_Account"}
        ):
            send_reports("unused", "123", "Hoy", "@example_account:456")
            self.assertEqual([x.args[1:] for x in sender.call_args_list], [("123", "Hoy"), ("456", "Hoy")])

    def test_secondary_mismatch_never_receives_report(self):
        with patch("telegram_report.send") as sender, patch(
            "telegram_report.api", return_value={"id": 456, "type": "private", "username": "not_matching"}
        ):
            with self.assertRaises(ReportError):
                send_reports("unused", "123", "Hoy", "@example_account:456")
            sender.assert_called_once_with("unused", "123", "Hoy")

    def test_deduplicate_same_recipient(self):
        with patch("telegram_report.send") as sender, patch("telegram_report.api") as api:
            send_reports("unused", "123", "Hoy", "@example_account:123")
            sender.assert_called_once()
            api.assert_not_called()

    def test_budget_and_dates_require_a_matching_quote(self):
        from telegram_report import matches_trip, valid_trip_filters
        f = {"travelStart": "2027-07-14", "travelEnd": "2027-07-18", "partySize": 5, "maxBudget": 500}
        o = dict(travelStart=f["travelStart"], travelEnd=f["travelEnd"], partySize=5, totalPrice=499, currency="EUR")
        self.assertTrue(valid_trip_filters(f))
        self.assertTrue(matches_trip(o, f))
        self.assertFalse(matches_trip(dict(o, totalPrice=None, price=74, priceUnit="noche"), f))
        self.assertFalse(matches_trip(dict(o, partySize=4, capacity=6), f))
        self.assertFalse(matches_trip(dict(o, travelEnd="2027-07-19"), f))
        self.assertFalse(valid_trip_filters(dict(f, travelEnd="2027-07-32")))

    def test_complete_report_includes_existing_offers_with_pagination(self):
        from telegram_report import full_catalogue
        f = {"region":"Cataluña","province":"","category":"camping","familyOnly":False,
             "query":"","priorityRegion":"Cataluña","priorityProvince":"Tarragona"}
        data = {"offers": [
            {"id":str(i),"title":f"Oferta {i}","region":"Cataluña","province":"Tarragona",
             "camping":"Camping de prueba","category":"camping","capacity":5,
             "url":"https://example.test/"+("z"*1300)+str(i)} for i in range(10)
        ] + [{"id":"other","title":"Oferta de fuera","region":"Madrid","province":"Madrid",
              "category":"camping","camping":"No corresponde","url":"https://example.org/"}]}
        pages = full_catalogue("Resumen", data, f)
        self.assertGreater(len(pages), 1)
        self.assertTrue(all(len(p.encode("utf-16-le"))//2 <= 3650 for p in pages))
        self.assertEqual(sum(p.count("https://example.test/") for p in pages), 10)
        self.assertNotIn("Oferta de fuera", "\n".join(pages))
