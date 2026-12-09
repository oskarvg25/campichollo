"""Actualización de ofertas consentidas; no extrae páginas comerciales."""
import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = "https://opendata.euskadi.eus/contenidos/ds_recursos_turisticos/campings_de_euskadi/opendata/alojamientos.json"
DIRECTORY_INFO = "https://opendata.euskadi.eus/catalogo/-/campings-de-euskadi/"
USER_AGENT = "RadarCampings/1.0 (catálogo de ofertas)"
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,120}\Z")
CATEGORIES = {"camping", "hotel", "vuelo", "otros"}
PT = {"Ocio", "Alimentación", "Restaurantes", "Gasolineras", "Otros"}
O_FIELDS = {"description", "expiresAt", "capacityEvidence", "source", "priceUnit", "reviewBy", "termsKey", "startDate", "endDate", "verifiedAt"}
P_FIELDS = {"description", "expiresAt", "reviewBy", "association", "campingId"}
LIMIT = 2 * 1024 * 1024

def utc(v):
    date = datetime.fromisoformat(v.replace("Z", "+00:00"))
    if date.tzinfo is None:
        raise ValueError("Fecha sin zona")
    return date.astimezone(timezone.utc)

def iso(v):
    return v.isoformat(timespec="seconds").replace("+00:00", "Z")

def https(v):
    return isinstance(v, str) and len(v) <= 1500 and (p := urlsplit(v)).scheme == "https" and bool(p.hostname) and not (p.username or p.password) and not any(ord(c) < 33 for c in v)

def txt(d, f, n=350):
    v = d.get(f)
    if not isinstance(v, str) or not v.strip() or len(v) > n or any(ord(c) < 32 for c in v):
        raise ValueError(f"{f}: texto inválido")
    return v.strip()

def valid_id(v):
    return isinstance(v, str) and bool(ID.fullmatch(v))

def normalize(d, *, partner=False, provider=None):
    if not isinstance(d, dict) or not valid_id(d.get("id")):
        raise ValueError("ID inválido")
    out = dict(id=f'{provider}:{d["id"]}' if provider else d["id"])
    req = ("name", "category", "province", "region", "association") if partner else ("title", "camping", "province", "region", "source")
    for f in req:
        out[f] = txt(d,f)
    if not https(d.get("url")):
        raise ValueError("URL HTTPS inválida")
    out["url"] = d["url"]
    for f in (P_FIELDS if partner else O_FIELDS) - set(req):
        if f in d:
            out[f] = txt(d,f,1500)
    if partner:
        if out["category"] not in PT:
            raise ValueError("Categoría comercial desconocida")
    else:
        category = d.get("category", "camping")
        if category not in CATEGORIES:
            raise ValueError("Categoría desconocida")
        out["category"] = category
        cap = d.get("capacity")
        minimum = 5 if category == "camping" else 1
        if category == "camping" or cap is not None:
            if type(cap) is not int or not minimum <= cap <= 40:
                raise ValueError("Capacidad no apta o no verificada")
            out["capacity"] = cap
        if not isinstance(d.get("familyDiscount", False), bool):
            raise ValueError("familyDiscount no es booleano")
        out["familyDiscount"] = d.get("familyDiscount", False)
        if "capacityEvidence" in out and not https(out["capacityEvidence"]):
            raise ValueError("Evidencia de capacidad no válida")
        if "stars" in d:
            if (category != "camping" or type(d["stars"]) is not int or d["stars"] not in (3,4,5)
                    or not https(d.get("starsEvidence")) or not valid_id(d.get("registrationId"))):
                raise ValueError("Estrellas sin identificación o evidencia oficial")
            out.update(stars=d["stars"], starsEvidence=d["starsEvidence"], registrationId=d["registrationId"])
        for key in ("travelStart", "travelEnd"):
            if key in d:
                raw_date = d[key]
                if not isinstance(raw_date, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", raw_date):
                    raise ValueError("Fecha de viaje inválida")
                out[key] = date.fromisoformat(raw_date).isoformat()
        if out.get("travelStart") and out.get("travelEnd") and out["travelStart"] > out["travelEnd"]:
            raise ValueError("Fechas de viaje invertidas")
        if "partySize" in d:
            people = d["partySize"]
            if type(people) is not int or not 1 <= people <= 99 or people > out.get("capacity", 99):
                raise ValueError("Ocupación de la cotización inválida")
            out["partySize"] = people
        if "totalPrice" in d:
            total = d["totalPrice"]
            if (type(total) not in (int,float) or not math.isfinite(total) or not 0 <= total <= 100_000
                    or abs(total * 100 - round(total * 100)) >= 0.00001
                    or d.get("currency") != "EUR" or "partySize" not in out
                    or not out.get("travelStart") or not out.get("travelEnd")):
                raise ValueError("El precio total debe ser en EUR y tener fechas y ocupación confirmadas")
            out.update(totalPrice=float(total), currency="EUR")
        if "price" in d:
            value = d["price"]
            if type(value) not in (int,float) or not 0 < value <= 100_000 or not math.isfinite(value):
                raise ValueError("Precio inválido")
            if d.get("currency") != "EUR":
                raise ValueError("Solo EUR")
            if not out.get("priceUnit") in ("noche", "estancia", "trayecto", "persona"):
                raise ValueError("Precio sin unidad")
            # Una clave estable que representa fechas, ocupación e impuestos, no el precio.
            if not out.get("termsKey"):
                raise ValueError("Oferta monetaria sin condiciones comparables")
            out.update(price=float(value),currency="EUR")
    for key in ("expiresAt", "reviewBy", "startDate", "endDate"):
        if key in out:
            out[key] = iso(utc(out[key]))
    return out

def alive(o, now):
    return all(key not in o or utc(o[key]) >= now for key in ("expiresAt", "reviewBy"))

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def fetch_json(url, token=None):
    if not https(url):
        raise ValueError("Se necesita una URL HTTPS")
    headers={"User-Agent":USER_AGENT,"Accept":"application/json"}
    if token:
        headers["Authorization"]="Bearer "+token
    with build_opener(NoRedirect()).open(Request(url,headers=headers),timeout=15) as response:
        payload=response.read(LIMIT+1)
        if len(payload)>LIMIT:
            raise ValueError("Fuente superior al límite de 2 MB")
    return json.loads(payload.decode("utf-8-sig"))

def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def write(path,payload):
    path=Path(path); tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload,ensure_ascii=False,indent=2,sort_keys=False)+"\n",encoding="utf-8")
    tmp.replace(path)

def discount(prev, new):
    # Nunca se comparan dos estancias/ocupaciones distintas ni un descuento nominal con un precio.
    attrs=("currency","capacity","category","priceUnit","termsKey","startDate","endDate","familyDiscount")
    if not prev or any(prev.get(k)!=new.get(k) for k in attrs):
        return None
    if not prev.get("price") or not new.get("price"):
        return None
    a,b=Decimal(str(prev["price"])),Decimal(str(new["price"]))
    pct=(a-b)*100/a
    return (float(pct),prev["price"]) if pct>=10 else None

def directory_counts(data):
    if not isinstance(data,list) or not data:
        raise ValueError("Catálogo oficial ausente")
    seen=set(); grouped=Counter()
    for row in data:
        if not isinstance(row,dict) or str(row.get("lodgingType")).strip().casefold()!="campings":
            continue
        key=row.get("signatura"); zone=row.get("territory")
        if isinstance(key,str) and key and isinstance(zone,str) and zone and key not in seen:
            seen.add(key); grouped[zone]+=1
    if not grouped:
        raise ValueError("El formato público ha cambiado")
    return {"source":"Open Data Euskadi · Gobierno Vasco","url":DIRECTORY_INFO,"campings":sum(grouped.values()),"byProvince":[{"province":a,"count":b} for a,b in sorted(grouped.items())]}

def schema(db):
    db.executescript("""
      CREATE TABLE IF NOT EXISTS offers (
        id TEXT PRIMARY KEY, provider TEXT NOT NULL, first_seen TEXT NOT NULL,
        last_seen TEXT NOT NULL, active INTEGER CHECK(active IN (0,1)), item TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS runs (at TEXT PRIMARY KEY, report TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS observations (
        offer_id TEXT NOT NULL REFERENCES offers(id), at TEXT NOT NULL REFERENCES runs(at),
        price REAL, currency TEXT, item TEXT NOT NULL, PRIMARY KEY (offer_id, at));
      CREATE TABLE IF NOT EXISTS events (
        id TEXT PRIMARY KEY, offer_id TEXT REFERENCES offers(id), at TEXT NOT NULL, item TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
      CREATE INDEX IF NOT EXISTS events_date ON events(at);
      CREATE TABLE IF NOT EXISTS partner_directory (
        id TEXT PRIMARY KEY, provider TEXT NOT NULL, first_seen TEXT NOT NULL,
        last_seen TEXT NOT NULL, active INTEGER CHECK(active IN (0,1)), item TEXT NOT NULL);
    """)

def unique_rows(items, *, partner=False, provider=None):
    if not isinstance(items,list) or len(items)>1000:
        raise ValueError("La lista no existe o pasa de 1000 entradas")
    vals={}
    for item in items:
        # Un feed autorizado puede tener campings sin la capacidad pedida.
        if not partner and isinstance(item,dict) and item.get("category","camping")=="camping" and (type(item.get("capacity")) is not int or item["capacity"]<5):
            if provider: continue
        row=normalize(item,partner=partner,provider=provider)
        if row["id"] in vals:
            raise ValueError("ID duplicado")
        vals[row["id"]]=row
    return vals

def update(data_dir, curated, providers, now, fetcher=fetch_json, use_directory=True):
    data_dir=Path(data_dir); data_dir.mkdir(parents=True,exist_ok=True)
    at=iso(now)
    if not isinstance(providers,list) or len(providers)>8:
        raise ValueError("Se permiten hasta ocho fuentes")
    groups={"curated":(unique_rows([{"verifiedAt":curated["verifiedAt"],**o} for o in curated["offers"]]),unique_rows(curated.get("partners",[]),partner=True))}
    errors=[]; conf=0; official=None
    for src in providers:
        pid=src.get("id")
        if not valid_id(pid) or pid=="curated" or ":" in pid or src.get("country")!="ES":
            raise ValueError("Identificador de fuente o país no válido")
        if src.get("authorized") is not True:
            continue
        conf+=1
        try:
            auth=src.get("tokenEnv")
            token=os.environ[auth] if auth else None
            raw=fetcher(src["url"],token)
            if raw.get("version")!=1:
                raise ValueError("versión desconocida")
            rows=unique_rows(raw["offers"],provider=pid)
            partner_rows=unique_rows(raw.get("partners",[]),partner=True,provider=pid)
            if pid in groups:
                raise ValueError("fuente duplicada")
            groups[pid]=(rows,partner_rows)
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:
            errors.append({"id":pid,"error":type(e).__name__})
    if use_directory:
        try:
            official=directory_counts(fetcher(DIRECTORY,None)); official["fetchedAt"]=at
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:
            errors.append({"id":"opendata-euskadi","error":type(e).__name__})
    db=sqlite3.connect(data_dir/"history.sqlite3")
    db.row_factory=sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    schema(db)
    if db.execute("SELECT 1 FROM runs WHERE at=?",(at,)).fetchone():
        db.close(); raise ValueError("Ya existe una ejecución con esa marca temporal")
    with db:
        db.execute("INSERT INTO runs VALUES (?,?)",(at,"{}"))
        if official:
            db.execute("INSERT OR REPLACE INTO metadata VALUES('directory',?)",(json.dumps(official),))
        else:
            old=db.execute("SELECT value FROM metadata WHERE key='directory'").fetchone()
            if old:
                official=json.loads(old["value"])
        fresh=Counter()
        for pid,(rows,partners) in groups.items():
            db.execute("UPDATE offers SET active=0 WHERE provider=?",(pid,))
            db.execute("UPDATE partner_directory SET active=0 WHERE provider=?",(pid,))
            for oid,o in rows.items():
                previous=db.execute("SELECT item,first_seen,last_seen FROM offers WHERE id=?",(oid,)).fetchone()
                live=alive(o,now)
                first=previous["first_seen"] if previous else at
                prev=json.loads(previous["item"]) if previous else None
                comparable=discount(prev,o)
                typ=("new" if not previous else "price_drop" if comparable else None) if live else None
                if comparable and live:
                    o={**o,"previousPrice":comparable[1]}
                elif prev and "previousPrice" in prev and o.get("price")==prev.get("price") and prev.get("termsKey")==o.get("termsKey"):
                    o={**o,"previousPrice":prev["previousPrice"]}
                item=json.dumps(o,ensure_ascii=False)
                unchanged_curated=pid=="curated" and previous and prev==o
                last_seen=previous["last_seen"] if unchanged_curated else at
                db.execute("""INSERT INTO offers VALUES(?,?,?,?,?,?)
                    ON CONFLICT(id) DO UPDATE SET last_seen=excluded.last_seen,active=excluded.active,item=excluded.item""",
                    (oid,pid,first,last_seen,int(live),item))
                if not unchanged_curated and (live or not previous):
                    db.execute("INSERT INTO observations VALUES(?,?,?,?,?)",(oid,at,o.get("price"),o.get("currency"),item))
                if typ:
                    eid=hashlib.sha256(f"{oid}|{typ}|{at}".encode()).hexdigest()[:20]
                    event={"id":eid,"offerId":oid,"type":typ,"date":at,"province":o["province"],"region":o["region"],"title":o["title"],"category":o["category"]}
                    if comparable and typ=="price_drop":
                        event.update(percent=round(comparable[0],2),price=o["price"],previousPrice=comparable[1])
                    db.execute("INSERT INTO events VALUES(?,?,?,?)",(eid,oid,at,json.dumps(event,ensure_ascii=False)))
                    fresh[typ]+=1
            for oid,o in partners.items():
                previous=db.execute("SELECT first_seen FROM partner_directory WHERE id=?",(oid,)).fetchone()
                db.execute("INSERT OR REPLACE INTO partner_directory VALUES(?,?,?,?,?,?)",
                           (oid,pid,previous["first_seen"] if previous else at,at,int(alive(o,now)),json.dumps(o,ensure_ascii=False)))
        # Si una fuente falla, no se borran sus últimas observaciones ni se finge que son recientes.
        # Una fuente retirada explícitamente queda archivada, no listada.
        configured={"curated"}|{s["id"] for s in providers if s.get("authorized") is True}
        for table in ("offers","partner_directory"):
            for row in db.execute(f"SELECT id,provider,item FROM {table} WHERE active=1").fetchall():
                if row["provider"] not in configured or not alive(json.loads(row["item"]),now):
                    db.execute(f"UPDATE {table} SET active=0 WHERE id=?",(row["id"],))
        archive=[{**json.loads(r["item"]),"firstSeen":r["first_seen"],"lastSeen":r["last_seen"],"active":bool(r["active"])}
                 for r in db.execute("SELECT * FROM offers ORDER BY first_seen DESC,id")]
        active=[{k:v for k,v in x.items() if k!="active"} for x in archive if x["active"]]
        active.sort(key=lambda x:(x["province"]!="Bizkaia",x["region"]!="Euskadi",-(x.get("stars") or 0),x["province"],x["camping"],x["id"]))
        partner_history=[{**json.loads(r["item"]),"firstSeen":r["first_seen"],"lastSeen":r["last_seen"],"active":bool(r["active"])}
                         for r in db.execute("SELECT * FROM partner_directory ORDER BY first_seen DESC,id")]
        partners=[{k:v for k,v in x.items() if k!="active"} for x in partner_history if x["active"]]
        partners.sort(key=lambda x:(x["province"]!="Bizkaia",x["category"],x["name"]))
        events = [json.loads(r["item"]) for r in db.execute("SELECT item FROM events ORDER BY at DESC,id")]
        by=Counter(o["province"] for o in active)
        last_run={"at":at,"status":"partial_error" if errors else "ok" if conf else "verified_catalog_only",
                  "activeOffers":len(active),"newOffers":fresh["new"],"priceDrops":fresh["price_drop"],
                  "providersConfigured":conf,"providerErrors":errors}
        db.execute("UPDATE runs SET report=? WHERE at=?",(json.dumps(last_run,ensure_ascii=False),at))
        summaries=[json.loads(r["report"]) for r in db.execute("SELECT report FROM runs ORDER BY at DESC")]
        reports={"totalDiscovered":len(archive),"observations":db.execute("SELECT COUNT(*) FROM observations").fetchone()[0],
                 "runs":len(summaries),"activeOffers":len(active),
                 "byProvince":[{"province":a,"count":b} for a,b in sorted(by.items())],"lastRun":last_run}
        if official: reports["directory"]=official
    db.close()
    cutoff=now-timedelta(days=45)
    base={"version":1,"generatedAt":at,"reports":reports}
    write(data_dir/"offers.json",{**base,"offers":active,"partners":partners,
                                    "events":[e for e in events if utc(e["date"])>=cutoff][:1000]})
    write(data_dir/"history.json",{**base,"offers":archive,"partners":partner_history,"events":events,"runs":summaries})
    return reports

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir",type=Path,default=ROOT/"data")
    parser.add_argument("--curated",type=Path,default=ROOT/"agent/curated.json")
    parser.add_argument("--providers",type=Path,default=ROOT/"agent/providers.json")
    parser.add_argument("--now",type=utc,default=datetime.now(timezone.utc))
    parser.add_argument("--no-directory",action="store_true",help="Sin la fuente externa; útil para pruebas")
    a=parser.parse_args()
    reports=update(a.data_dir,read(a.curated),read(a.providers),a.now,use_directory=not a.no_directory)
    print(json.dumps(reports,ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
