import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from update import DIRECTORY, normalize, update, utc

def day(n):
    return utc(f"2026-12-{n:02d}T06:00:00Z")

def offer(ident="one", price=100, **kw):
    d=dict(id=ident, title="Oferta de prueba", camping="Alojamiento de prueba", province="Bizkaia",
           region="Euskadi", capacity=6,url="https://example.org/oferta",source="Prueba autorizada",
           currency="EUR",priceUnit="estancia",termsKey="6 personas, mismas fechas e IVA",price=price)
    return {**d,**kw}

SRC = {"id":"sample","url":"https://example.org/offers.json","country":"ES","authorized":True}
CURATED={"verifiedAt":"2026-12-08","offers":[],"partners":[]}

class TestUpdater(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.data=Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.rows=[]
        self.offline=False
        self.downloads=[]

    def fake(self,url,token):
        self.downloads.append(url)
        if url==DIRECTORY:
            return [
                {"lodgingType":"Campings","signatura":"p1","territory":"Bizkaia","capacity":"500"},
                {"lodgingType":"Campings","signatura":"p1","territory":"Bizkaia","capacity":"500"},
                {"lodgingType":"Autocaravanas","signatura":"p2","territory":"Bizkaia","capacity":"500"},
            ]
        if self.offline: raise OSError("Temporal")
        return {"version":1,"offers":self.rows}

    def run_job(self,n,providers=None,curated=None):
        update(self.data,curated or CURATED,[SRC] if providers is None else providers,day(n),self.fake)
        return self.read("offers.json")

    def read(self,f):
        return json.loads((self.data/f).read_text())

    def test_exact_ten_and_smaller_and_dedup(self):
        self.rows=[offer("one",100),offer("two",100)]
        r=self.run_job(9)
        self.assertEqual(len(r["events"]),2)
        self.rows=[offer("one",90),offer("two",90.01)]
        r=self.run_job(10)
        drops=[e for e in r["events"] if e["type"]=="price_drop"]
        self.assertEqual([(x["offerId"],x["percent"]) for x in drops],[("sample:one",10.)])
        self.assertEqual(r["reports"]["directory"]["campings"],1)
        r=self.run_job(11)
        self.assertEqual(len(r["events"]),3)
        self.assertEqual(r["reports"]["lastRun"]["priceDrops"],0)
        self.assertEqual(r["reports"]["observations"],6)
        self.assertEqual(r["reports"]["runs"],3)

    def test_changed_dates_never_alert(self):
        self.rows=[offer(termsKey="6 personas y fechas A")]
        self.run_job(9)
        self.rows=[offer(price=60,termsKey="6 personas y fechas B")]
        r=self.run_job(10)
        self.assertFalse(any(e["type"]=="price_drop" for e in r["events"]))

    def test_preserve_failure_and_archive_expiry(self):
        self.rows=[offer(expiresAt="2026-12-11T00:00:00Z")]
        self.run_job(9)
        self.offline=True
        r=self.run_job(10)
        self.assertEqual(r["offers"][0]["lastSeen"], "2026-12-09T06:00:00Z")
        self.assertEqual(r["reports"]["lastRun"]["status"],"partial_error")
        r=self.run_job(11)
        self.assertEqual(r["offers"],[])
        h=self.read("history.json")
        self.assertEqual(len(h["offers"]),1)
        self.assertFalse(h["offers"][0]["active"])
        self.assertEqual(h["events"][0]["province"],"Bizkaia")
        db=sqlite3.connect(self.data/"history.sqlite3")
        try:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM observations").fetchone()[0],1)
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0],"ok")
        finally:
            db.close()

    def test_removed_source_archives(self):
        self.rows=[offer()]
        self.run_job(9)
        r=self.run_job(10,providers=[])
        self.assertEqual(r["offers"],[])
        self.assertEqual(r["reports"]["totalDiscovered"],1)
        self.assertEqual(r["reports"]["lastRun"]["status"],"verified_catalog_only")

    def test_unapproved_source_not_requested(self):
        r=self.run_job(9,providers=[{**SRC,"authorized":False}])
        self.assertEqual(self.downloads,[DIRECTORY])
        self.assertEqual(r["reports"]["lastRun"]["providersConfigured"],0)

    def test_capacity_filters_one_unit_and_other_categories(self):
        hotel=offer("hotel",category="hotel"); del hotel["capacity"]
        self.rows=[offer("small",capacity=4),offer("normal",capacity=6),hotel]
        r=self.run_job(9)
        self.assertEqual({x["category"] for x in r["offers"]},{"camping","hotel"})
        self.assertEqual(len(r["offers"]),2)
        self.assertNotIn("capacity",next(x for x in r["offers"] if x["category"]=="hotel"))

    def test_partner_gate_and_curated_verification_date(self):
        partner=dict(id="p",name="Tienda",category="Alimentación",province="Bizkaia",
                     region="Euskadi",association="Acuerdo verificado",url="https://example.org",
                     expiresAt="2026-12-10T00:00:00Z")
        c={**CURATED,"offers":[offer()],"partners":[partner]}
        self.assertEqual(len(self.run_job(9,providers=[],curated=c)["partners"]),1)
        r=self.run_job(10,providers=[],curated=c)
        self.assertEqual(r["offers"][0]["verifiedAt"],"2026-12-08")
        self.assertEqual(r["reports"]["observations"],1)
        self.assertEqual(r["partners"],[])
        self.assertFalse(self.read("history.json")["partners"][0]["active"])

    def test_unsafe_url_or_unclear_price_rejected(self):
        with self.assertRaises(ValueError):
            normalize(offer(url="javascript:alert(1)"))
        d=offer(); del d["termsKey"]
        with self.assertRaises(ValueError):
            normalize(d)

if __name__=="__main__":
    unittest.main()
