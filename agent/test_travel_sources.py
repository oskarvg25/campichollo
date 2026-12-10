import json
from pathlib import Path
import tempfile
import unittest

from travel_sources import dataset, discover, query, refresh, seed, FEEDS, API


def record(slug="a000-ejemplo", title="Registro de hoteles y campings"):
    return {"_about":"https://datos.gob.es/catalogo/"+slug,"title":[{"_lang":"ca","_value":"Altres"},
        {"_lang":"es","_value":title}],"spatial":"http://datos.gob.es/recurso/sector-publico/territorio/Provincia/Tarragona",
        "license":"https://creativecommons.org/licenses/by/4.0/",
        "distribution":{"accessURL":"https://ejemplo.invalid/archivo.csv"}}


class TravelSourcesTests(unittest.TestCase):
    def test_api_metadata_and_territory(self):
        item=dataset(record())
        self.assertIn("camping",item["categorias"])
        self.assertIn("hotel",item["categorias"])
        self.assertEqual(item["zonas"],["Cataluña"])
        self.assertEqual(item["provincias"],["Tarragona"])
        self.assertFalse(item["integrado"])
        self.assertFalse(item["precioEnDirecto"])
        self.assertNotIn("accessURL",item)
        self.assertIsNone(dataset({**record(),"_about":"https://somewhere.invalid/catalogo/fake"}))

    def test_cursor_data_is_never_used_as_a_url(self):
        pages=[
            {"items":[record()],"next":"http://somewhere.invalid/"},
            {"items":[record(),record("b000-segundo")]}]
        out,status=discover(pages.__getitem__,lambda _:None)
        self.assertEqual(len(out),2)
        self.assertFalse(status["topeAlcanzado"])

    def test_on_outage_keep_last_catalogue(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"catalogo.json"
            refresh(path,lambda p:{"items":[record()]},lambda _:None)
            before=path.read_bytes()
            def fail(page):
                raise OSError("Temporal")
            with self.assertRaises(OSError):
                refresh(path,fail)
            self.assertEqual(path.read_bytes(),before)

    def test_followup_expands_beyond_initial_block(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"catalogo.json"
            refresh(path,lambda p:{"items":[record(f"a{p}-ejemplo")],"next":True},lambda _:None)
            called=[]
            def next_pages(p):
                called.append(p)
                return {"items":[record(f"a{p}-ejemplo")],"next":p<28}
            result=refresh(path,next_pages,lambda _:None)
            self.assertEqual(called,[0,1,2,3,4,25,26,27,28])
            self.assertEqual(result["recuento"]["metadatos_api"],29)
            self.assertIsNone(result["catalogoEstatal"]["proximaPagina"])

    def test_curated_coverage_automation_and_blocking(self):
        entries=seed()
        self.assertGreaterEqual(len({s["zonas"][0] for s in entries.values()}-{"*"}),19)
        self.assertTrue(all(entries[url]["integrado"] for _,url,_ in FEEDS.values()))
        self.assertTrue(entries[API]["integrado"])
        self.assertEqual(entries["https://www.booking.com/"]["acceso"],"requiere_permiso")
        self.assertFalse(entries["https://www.booking.com/"]["integrado"])

    def test_zone_filter_respects_provinces(self):
        entries=list(seed().values())+[dataset(record())]
        x=query({"fuentes":entries},[],category="camping",zone="Girona")
        self.assertNotIn("Registro de hoteles y campings",{v["nombre"] for v in x["fuentesRecomendadas"]})
        y=query({"fuentes":entries},[],category="camping",zone="Tarragona")
        self.assertIn("Registro de hoteles y campings",{v["nombre"] for v in y["fuentesRecomendadas"]})

    def test_exact_price_dates_and_party(self):
        good={"category":"camping","region":"Cataluña","province":"Tarragona","travelStart":"2027-07-01",
              "travelEnd":"2027-07-05","partySize":5,"currency":"EUR","totalPrice":480,"familyDiscount":True}
        wrong=({**good,"partySize":4},{**good,"totalPrice":None},{**good,"travelEnd":"2027-07-03"},
               {**good,"currency":"USD"},{**good,"familyDiscount":False})
        x=query({},[good,*wrong],category="camping",zone="Tarragona",start="2027-07-01",end="2027-07-05",people=5,budget=500,family=True)
        self.assertEqual(x["ofertasQueCumplen"],[good])
        with self.assertRaises(ValueError):
            query({},[],people=5,budget=500)
