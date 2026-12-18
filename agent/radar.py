"""Radar de canales RSS publicados; guarda enlaces, no precios ni contenidos."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import hashlib
from html import unescape
import json
from pathlib import Path
import re
import unicodedata
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import build_opener, Request
import xml.etree.ElementTree as ET
from update import NoRedirect, https, iso, utc, write
from travel_sources import FEEDS

ROOT = Path(__file__).resolve().parents[1]

SOURCES = {k: (name, url) for k, (name, url, _) in FEEDS.items()}
LIMIT = 1024 * 1024
AGE = timedelta(days=45)
PRUNE = timedelta(days=180)
PARSER_VERSION = 2
DEAL = re.compile(r"\b(?:ofertas?|promos?|promociones?|descuentos?|ventajas? exclusivas?|convenios?|vales? (?:de|descuento)|hirubonos?|hirudendas?|precio (?:especial|reducido))\b")

CONCRETE = re.compile(r"(?:[1-9]\d?(?:[,.]\d+)?\s*%\s*(?:de\s*)?(?:dto|descuento)|descuento\s+(?:de\s+)?(?:hasta\s+)?[1-9]\d?\s*%|[1-9]\d*\s*(?:€|euros?)\s+(?:(?:adicionales|extra)\s+)?(?:en|de)\s+(?:vales?|descuentos?)|\bvales?\s+(?:por valor )?de\s+[1-9]\d*\s*(?:€|euros?))")
CAMPING = re.compile(r"\b(?:camping|campings|bungalows?|glamping|autocaravanas?|mobile homes?|mobil homes?)\b")
TOPICS = re.compile(r"\b(?:hoteles?|vuelos?|avion|viajes?|escapadas?|ocio|esqui|cine|circo|restaurantes?|compras?|alimentacion|gasolineras?|carburantes?|eroski|tren|entradas?)\b")
LIMITED_OR_CLOSED = re.compile(r"\b(?:agotad[oa]s?|caducad[oa]s?|finalizad[oa]s?|ampliacion (?:de |del )?plazo|ganador(?:es|as)?|sorteos?|cuatro hijos|4 hijos|cuatro hijas|4 hijas)\b")


def normalized(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)).casefold()


def clean(s):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", s or "")).split())


def fetch(url, validators):
    headers = {"User-Agent": "Campichollo RSS/1.1 (+https://github.com/oskarvg25/campichollo)", "Accept": "application/rss+xml, application/xml, text/xml"}
    for key in ("ETag", "Last-Modified"):
        if validators.get(key):
            headers["If-" + ("None-Match" if key == "ETag" else "Modified-Since")] = validators[key]
    # Reintentos acotados solo para fallos transitorios. No repetir 4xx/429
    # (respetar las restricciones de la fuente), errores XML ni respuestas 304.
    for attempt in range(3):
        try:
            with build_opener(NoRedirect()).open(Request(url, headers=headers), timeout=12) as res:
                payload = res.read(LIMIT + 1)
                if len(payload) > LIMIT:
                    raise ValueError("RSS demasiado grande")
                return payload, {k: res.headers[k][:180] for k in ("ETag", "Last-Modified") if res.headers.get(k)}
        except HTTPError as exc:
            if exc.code == 304:
                return None, validators
            if exc.code not in (500, 502, 503, 504) or attempt == 2:
                raise
        except (URLError, TimeoutError, ConnectionError):
            if attempt == 2:
                raise
        time.sleep(2 ** attempt)


def parse(payload, source, now, camping=None):
    label, feed_url = source
    if re.search(rb"<!\s*(?:DOCTYPE|ENTITY)\b", payload, flags=re.I):
        raise ValueError("Declaración XML no admitida")
    root = ET.fromstring(payload)
    channel = root.find("channel") if root.tag == "rss" else None
    if channel is None:
        raise ValueError("Canal RSS inválido")
    seen = []
    for item in channel.findall("item")[:100]:
        published = item.findtext("pubDate")
        link = item.findtext("link", "").strip()
        title = clean(item.findtext("title"))
        if not title or not published or not https(link):
            continue
        p = urlsplit(link)
        if p.hostname != urlsplit(feed_url).hostname:
            continue
        try:
            date = parsedate_to_datetime(published).astimezone(timezone.utc)
        except (ValueError, TypeError, OverflowError):
            continue
        if not now - AGE <= date <= now + timedelta(hours=12):
            continue
        # Solo detecta indicios. Nunca infiere precio, vigencia o capacidad.
        cue = normalized(title + " " + clean(item.findtext("description"))[:450])
        if not DEAL.search(cue):
            continue
        url = urlunsplit((p.scheme, p.netloc, p.path, p.query, ""))
        stable_id = hashlib.sha256(url.encode()).hexdigest()[:20]
        seen.append((stable_id, {"id": stable_id, "source": label, "title": title[:240], "url": url,
                                 "publishedAt": iso(date), "status": "pendiente_de_verificar",
                                 "signal": camping_signal(cue, camping) if camping is not None else alert_signal(cue, label)}))
    return dict(seen)


def camping_signal(cue, reg):
    # No se extrapola capacidad de una parcela, del camping entero o de otra unidad.
    if not reg or reg.get("stars") not in (3,4,5) or LIMITED_OR_CLOSED.search(cue):
        return None
    if not (CONCRETE.search(cue) or DEAL.search(cue) and re.search(r"[-−]\s*[1-9]\d?\s*%", cue)):
        return None
    if re.search(r"\bsolo (?:en |para )?parcelas?\b|\bexclusiv[oa]s? (?:en |para )?parcelas?\b",cue):
        return None
    m = re.search(r"\b(?:bungalo(?:w|s)?s?|mobil homes?|cabanas?)\b[^.!?:;]{0,40}?\b([5-9]|1[0-2])\s+(?:personas?|plazas?)\b", cue)
    if not m:
        return None
    return {"category":"camping", "region":"Cataluña", "province":reg["province"],
            "capacity":int(m[1]), "stars":reg["stars"],
            "familyDiscount":bool(re.search(r"\bfamilias? numerosas?\b",cue))}

def alert_signal(cue, label):
    if not CONCRETE.search(cue) or not TOPICS.search(cue) or CAMPING.search(cue) or LIMITED_OR_CLOSED.search(cue):
        return None
    category = "hotel" if re.search(r"\bhoteles?\b", cue) else "vuelo" if re.search(r"\b(?:vuelos?|avion)\b", cue) else "otros"
    region = "Asturias" if label in ("Turismo Asturias", "Turismo Asturias - Escapadas") else ""
    province = region
    for term, dest in (("bizkaia", ("Euskadi", "Bizkaia")), ("gipuzkoa", ("Euskadi", "Gipuzkoa")),
                       ("tarragona", ("Cataluña", "Tarragona")), ("salou", ("Cataluña", "Tarragona")),
                       ("castellon", ("Comunitat Valenciana", "Castellón"))):
        if re.search(r"\b"+term+r"\b", cue):
            region, province = dest
            break
    return {"category": category, "region": region, "province": province,
            "familyDiscount": bool(re.search(r"\bfamilias? numerosas?\b", cue) or
                label in ("Hirukide", "FANUCOVA") and re.search(r"\bsoci[oa]s?\b", cue))}


def scan(path, now, fetcher=fetch, new_file=None):
    path = Path(path)
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    state = old.get("sources", {})
    register = path.with_name("campings-prioritarios.json")
    registry = json.loads(register.read_text(encoding="utf-8")) if register.exists() else {}
    priority_by_id = {i["registrationId"]:i for i in registry.get("campingsByRegion", {}).get("Cataluña", [])}
    archive = {x["id"]: x for x in old.get("discoveries", []) if utc(x["detectedAt"]) >= now - PRUNE}

    def checked(item):
        key, source = item
        prev = state.get(key, {})
        try:
            payload, validators = fetcher(source[1], prev.get("validators", {}) if old.get("parserVersion") == PARSER_VERSION else {})
            camp = priority_by_id.get("KT-000085", {}) if key == "camping-la-pineda" else None
            rows = parse(payload, source, now, camping=camp) if payload is not None else {}
            return key, {"name": source[0], "url": source[1], "status": "ok", "validators": validators}, rows
        except (OSError, ValueError, ET.ParseError) as error:
            reason = f"HTTP {error.code}" if isinstance(error, HTTPError) else type(error).__name__
            return key, {**prev, "name": source[0], "url": source[1], "status": "error", "reason": reason,
                         "validators": prev.get("validators", {}) if old.get("parserVersion") == PARSER_VERSION else {}}, {}

    new_state = {}
    new = []
    with ThreadPoolExecutor(max_workers=5) as pool:
        for key, details, rows in pool.map(checked, SOURCES.items()):
            new_state[key] = details
            print(f"{details['name']}: {details['status']} {details.get('reason', '')}".rstrip())
            camp = priority_by_id.get("KT-000085", {}) if key == "camping-la-pineda" else {}
            for key, row in rows.items():
                fresh = key not in archive
                created = {**row, "detectedAt": iso(now) if fresh else archive[key]["detectedAt"]}
                if camp.get("stars") in (3,4,5):
                    created.update(stars=camp["stars"], region="Cataluña", province=camp["province"],
                                   registrationId=camp["registrationId"])
                archive[key] = created
                if fresh and row["signal"] and utc(row["publishedAt"]) >= now - timedelta(hours=48):
                    new.append(created)
    rev = {"version": 1, "parserVersion": PARSER_VERSION, "sources": new_state, "discoveries": sorted(archive.values(), key=lambda d: (d.get("stars", 0), d["detectedAt"], d["id"]), reverse=True)}
    if rev != old:
        write(path, rev)
    if new_file:
        write(new_file, {"discoveries": new})
    print(f"Señales nuevas de descuento: {len(new)}. Historial: {len(archive)}.")
    return rev


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "data/discoveries.json")
    parser.add_argument("--new-file", type=Path)
    args = parser.parse_args()
    scan(args.out, datetime.now(timezone.utc), new_file=args.new_file)


if __name__ == "__main__":
    main()
