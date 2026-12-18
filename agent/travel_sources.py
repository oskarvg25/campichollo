"""Mantiene un directorio para Campichollo. Solo descarga metadatos de una API oficial."""
import argparse
from collections import Counter
import csv
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import time
import unicodedata
from urllib.parse import unquote, urlencode, urlsplit
from urllib.request import build_opener, Request
from zoneinfo import ZoneInfo
from update import NoRedirect
from telegram_report import date_filter, matches_trip, region_key
from camping_index import SOURCE as CAMPING_DATASETS

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "data/fuentes-viajes-base.tsv"
CATALOG = ROOT / "data/fuentes-viajes.json"
API = "https://datos.gob.es/apidata/catalog/dataset/theme/turismo"
DOC = "https://datos.gob.es/es/accessible-apidata"
LIMIT = 25
CATEGORIES = ("viaje","hotel","camping","rural","apartamento","vuelo","tren","bus",
              "ferry","crucero","coches","ocio","restaurante","alimentacion","gasolinera")
PATTERNS = {
    "hotel": r"hotel(?:es|er[ao]s?)?|hostales?|paradores?",
    "camping": r"camping[s]?|campaments?|campamentos? (?:de turismo|turisticos?)|glamping|autocaravanas?",
    "rural": r"(?:turismo|alojamiento[s]?|casa[s]?) rural(?:es)?|agroturismo",
    "apartamento": r"apartamento[s]?|vivienda[s]? (?:turistica[s]?|de uso turistico)",
    "viaje": r"turistic[oa]s?|turismo|viajes?|excursiones?|escapadas?",
    "vuelo": r"aeropuertos?|vuelos?|aviacion|aereo[s]?",
    "tren": r"trenes?|ferrocarril(?:es)?|ferroviari[oa]s?",
    "bus": r"autobus(?:es)?|transporte interurbano",
    "ferry": r"ferr(?:y|is|ies)|transporte maritimo",
    "crucero": r"cruceros?",
    "coches": r"alquiler de (?:vehiculos|coches)",
    "ocio": r"ocio|museos?|monumentos?|senderismo|rutas?|fiestas?|eventos?|playas?|balnearios?",
    "restaurante": r"restaurantes?|restauracion|gastronomia",
    "alimentacion": r"alimentacion|mercados? municipales?",
    "gasolinera": r"gasolineras?|carburantes?",
}
REG = {
    "andalucia":"Andalucía","aragon":"Aragón","asturias":"Asturias","principadodeasturias":"Asturias",
    "illesbalears":"Illes Balears","baleares":"Illes Balears","islasbaleares":"Illes Balears","canarias":"Canarias",
    "cantabria":"Cantabria","castillalamancha":"Castilla-La Mancha","castillayleon":"Castilla y León",
    "cataluna":"Cataluña","catalunya":"Cataluña","comunitatvalenciana":"Comunitat Valenciana",
    "comunidadvalenciana":"Comunitat Valenciana","valencia":"Comunitat Valenciana",
    "extremadura":"Extremadura","galicia":"Galicia","madrid":"Comunidad de Madrid",
    "comunidaddemadrid":"Comunidad de Madrid","murcia":"Región de Murcia","regiondemurcia":"Región de Murcia",
    "navarra":"Navarra","comunidadforaldenavarra":"Navarra","euskadi":"Euskadi","paisvasco":"Euskadi",
    "larioja":"La Rioja","rioja":"La Rioja","ceuta":"Ceuta","melilla":"Melilla",
}
PROVINCES = {
    "Andalucía":"almeria cadiz cordoba granada huelva jaen malaga sevilla",
    "Aragón":"huesca teruel zaragoza","Asturias":"asturias","Illes Balears":"illesbalears baleares",
    "Canarias":"laspalmas santacruzdetenerife","Cantabria":"cantabria",
    "Castilla-La Mancha":"albacete ciudadreal cuenca guadalajara toledo",
    "Castilla y León":"avila burgos leon palencia salamanca segovia soria valladolid zamora",
    "Cataluña":"barcelona girona gerona lleida lerida tarragona",
    "Comunitat Valenciana":"alicante alacant castellon castello valencia",
    "Extremadura":"badajoz caceres","Galicia":"acoruna lacoruna lugo ourense orense pontevedra",
    "Comunidad de Madrid":"madrid","Región de Murcia":"murcia","Navarra":"navarra",
    "Euskadi":"alava araba bizkaia vizcaya gipuzkoa guipuzcoa","La Rioja":"larioja rioja",
    "Ceuta":"ceuta","Melilla":"melilla",
}
FEEDS = {
    "hirukide": ("Hirukide", "https://hirukide.com/feed/", "Euskadi"),
    "camping-la-pineda": ("Camping La Pineda de Salou", "https://campinglapineda.com/feed/", "Cataluña"),
    "campings-cv": ("Federación de Campings de la Comunitat Valenciana", "https://www.campingscomunidadvalenciana.es/feed/", "Comunitat Valenciana"),
    "fanucova": ("FANUCOVA", "https://www.fanucova.org/feed/", "Comunitat Valenciana"),
    "turismo-asturias": ("Turismo Asturias", "https://www.turismoasturias.es/rss-ofertas-y-escapadas/-/asset_publisher/JOzDi2yxrsee/rss", "Asturias"),
    "turismo-asturias-escapadas": ("Turismo Asturias - Escapadas", "https://www.turismoasturias.es/rss-ofertas-y-escapadas/-/asset_publisher/N4BJvXMWXua9/rss", "Asturias"),
}


def norm(value):
    return "".join(c for c in unicodedata.normalize("NFD", value.casefold()) if not unicodedata.combining(c))


def key(value):
    return re.sub(r"[^a-z0-9]","",norm(value))


def as_list(value):
    return value if isinstance(value,list) else [value] if value else []


def lang_title(value):
    texts = as_list(value)
    for t in sorted(texts,key=lambda t: 0 if isinstance(t,dict) and t.get("_lang") == "es" else 1):
        v = t.get("_value") if isinstance(t,dict) else t
        if isinstance(v,str) and v.strip():
            return " ".join(v.split())[:220]
    return ""


def allowed_url(value):
    if not isinstance(value,str):
        return False
    try:
        p = urlsplit(value)
        return p.scheme == "https" and bool(p.hostname) and not p.username and not p.password
    except ValueError:
        return False


def source_id(url):
    return hashlib.sha256(url.encode()).hexdigest()[:20]


def territories(value):
    regions, provinces = set(), set()
    for entry in as_list(value):
        if not isinstance(entry,str) or not entry.startswith(("https://datos.gob.es/recurso/sector-publico/territorio/", "http://datos.gob.es/recurso/sector-publico/territorio/")):
            continue
        path = unquote(urlsplit(entry).path)
        match = re.search(r"/(Provincia|Autonomia)/([^/]+)$",path)
        if not match:
            continue
        kind, place = match.groups()
        k = key(place)
        if kind == "Provincia":
            provinces.add(place.replace("-"," "))
            regions.update(r for r, labels in PROVINCES.items() if k in labels.split())
        elif k in REG:
            regions.add(REG[k])
    return sorted(regions), sorted(provinces)


def dataset(raw):
    title = lang_title(raw.get("title"))
    info = raw.get("_about")
    if not title or not isinstance(info,str):
        return None
    match = re.fullmatch(r"https?://datos\.gob\.es/(?:es/)?catalogo/([a-z0-9][a-z0-9-]{1,250})/?",info)
    if not match:
        return None
    url = "https://datos.gob.es/es/catalogo/" + match[1]
    topics = norm(title + " " + " ".join(filter(None,[lang_title(x) for x in as_list(raw.get("keyword"))])))
    cats = [c for c,p in PATTERNS.items() if re.search(r"\b(?:" + p + r")\b",topics)]
    if not cats:
        return None
    regions, provinces = territories(raw.get("spatial"))
    lic = raw.get("license")
    return {"id":source_id(url),"nombre":title,"url":url,"categorias":cats,"zonas":regions,
            "provincias":provinces,"acceso":"metadatos_api","integrado":False,"precioEnDirecto":False,
            "licencia":lic if isinstance(lic,str) and lic.startswith(("http://","https://")) else None,
            "evidencia":DOC}


def read_api(page):
    url = API+"?"+urlencode({"_pageSize":50,"_page":page})
    req = Request(url,headers={"User-Agent":"Campichollo Directorio/1.0 (+https://github.com/oskarvg25/campichollo)",
                               "Accept":"application/json"})
    with build_opener(NoRedirect()).open(req,timeout=22) as response:
        payload = response.read(8 * 1024 * 1024 + 1)
    if len(payload) > 8 * 1024 * 1024:
        raise ValueError("Respuesta demasiado grande.")
    result = json.loads(payload)["result"]
    if result.get("page") != page or not isinstance(result.get("items"),list):
        raise ValueError("La API devolvió otra página.")
    return result


def discover(fetch=read_api, pause=time.sleep, *, start_page=0, limit=LIMIT):
    data = {}
    finished = False
    for p in range(start_page,start_page+limit):
        response = fetch(p)
        if p == 0 and not response["items"]:
            raise ValueError("La API devolvió un catálogo vacío.")
        for raw in response["items"]:
            d = dataset(raw) if isinstance(raw,dict) else None
            if d:
                data[d["url"]] = d
        if not response.get("next") or not response["items"]:
            finished = True
            break
        pause(0.7)
    if start_page == 0 and not data:
        raise ValueError("Sin metadatos turísticos válidos.")
    return data, {"estado":"ok", "paginas":p-start_page+1,
                  "topeAlcanzado":not finished, "proximaPagina":None if finished else p+1}


def seed():
    with BASE.open(encoding="utf-8",newline="") as f:
        rows = list(csv.DictReader(f,delimiter="\t"))
    entries = {}
    def add(name,url,categories,zones,access,integrated=False,evidence=None,adapter=None):
        if not allowed_url(url) or not set(categories) <= set(CATEGORIES) or url in entries:
            raise ValueError("Entrada base inválida o duplicada: "+str(name))
        entries[url] = {"id":source_id(url),"nombre":name,"url":url,"categorias":categories,"zonas":zones,
            "acceso":access,"integrado":integrated,"precioEnDirecto":False}
        if evidence:
            entries[url]["evidencia"] = evidence
        if adapter:
            entries[url]["adaptador"] = adapter
    for row in rows:
        mode = "manual"
        proof = None
        if row["nombre"] == "Booking.com":
            mode, proof = "requiere_permiso", "https://www.booking.com/content/terms.html"
        if row["nombre"] == "Amadeus for Developers":
            mode, proof = "api_no_conectada", row["url"]
        add(row["nombre"],row["url"],row["categorias"].split(","),[row["zona"]],mode,evidence=proof)
    for k,(label,url,region) in FEEDS.items():
        parent = next((r for r in rows if r["nombre"]==label),None)
        cats = parent["categorias"].split(",") if parent else ["camping"]
        add(label+" · RSS",url,cats,[region],"rss",True,url,"radar:"+k)
    for region,(info,endpoint) in CAMPING_DATASETS.items():
        add("Registro de campings · "+region,info,["camping"],[region],"datos_abiertos",True,endpoint,"camping_index")
    add("Datos.gob.es · API de metadatos turísticos",API,list(CATEGORIES),["*"],"api_metadatos",True,DOC,"travel_sources")
    return entries


def load(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def write(path,value):
    raw = json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+"\n"
    if not path.exists() or path.read_text(encoding="utf-8") != raw:
        temp = path.with_suffix(".tmp")
        temp.write_text(raw,encoding="utf-8")
        temp.replace(path)


def refresh(path=CATALOG, fetch=read_api, pause=time.sleep):
    old = load(path)
    state = old.get("catalogoEstatal",{})
    previous = {v["url"]:v for v in old.get("fuentes",[]) if v["acceso"]=="metadatos_api"}
    if previous:
        cursor = state.get("proximaPagina")
        if type(cursor) is not int or cursor < 5:
            cursor = max(5,state.get("paginas",5)) if "proximaPagina" not in state else 5
        recent, head = discover(fetch,pause,limit=5)
        if head["topeAlcanzado"]:
            pause(0.7)
            older, tail = discover(fetch,pause,start_page=cursor,limit=LIMIT-5)
        else:
            older, tail = {}, {"paginas":0,"topeAlcanzado":False,"proximaPagina":None}
        found = {**previous, **recent, **older}
        result = {**tail,"estado":"ok","paginas":head["paginas"]+tail["paginas"],
                  "paginaHistoricaDesde":cursor if tail["paginas"] else None}
    else:
        found, result = discover(fetch,pause)
    entries = {**found, **seed()}
    payload = {"version":1,"catalogoEstatal":result,"fuentes":sorted(entries.values(),
        key=lambda v: (not v["integrado"],norm(v["nombre"]),v["url"])),
        "recuento":dict(Counter(v["acceso"] for v in entries.values()))}
    write(path,payload)
    return payload


def query(data, offers, *, category="", zone="", start=None, end=None, people=None, budget=None, family=False):
    if category and category not in CATEGORIES:
        raise ValueError("Tipo de viaje inválido.")
    if any(v is not None and not date_filter(v) for v in (start,end)) or (start and end and end < start):
        raise ValueError("Fechas inválidas. Usa AAAA-MM-DD.")
    if people is not None and (type(people) is not int or not 1<=people<=99):
        raise ValueError("Indica un número de viajeros entre 1 y 99.")
    if budget is not None and (not math.isfinite(budget) or budget<=0 or not (start and end and people)):
        raise ValueError("Para comprobar el precio total indica también las dos fechas y el número de personas.")
    zk = key(zone)
    zreg = REG.get(zk) or next((r for r,ps in PROVINCES.items() if zk in ps.split()),"")
    is_province = zone and zk not in REG
    def in_zone(source):
        zones = source.get("zonas",[])
        provs = source.get("provincias",[])
        if not zone or "*" in zones:
            return True
        if is_province and provs and zk not in {key(p) for p in provs}:
            return False
        return zk in {key(v) for v in zones+provs} or (zreg and zreg in zones)
    sources = [s for s in data.get("fuentes",[]) if (not category or category in s["categorias"]) and in_zone(s)]
    expected = {"travelStart":start,"travelEnd":end,"partySize":people,"maxBudget":budget}
    now = datetime.now(ZoneInfo("Europe/Madrid"))
    valid = []
    for offer in offers:
        cat = offer.get("category","camping")
        if category and category != cat and not (category=="viaje" and cat in ("hotel","camping","vuelo","rural","apartamento")):
            continue
        if family and offer.get("familyDiscount") is not True:
            continue
        offer_zone = offer.get("region") or ""
        if zone and not (key(offer.get("province") or "")==zk or (not is_province and region_key(offer_zone)==region_key(zreg or zone))):
            continue
        verified = True
        for field in ("expiresAt","reviewBy"):
            try:
                value = offer.get(field)
                if value and datetime.fromisoformat(value.replace("Z","+00:00")) < now:
                    verified = False
            except (TypeError,ValueError):
                verified = False
        if verified and matches_trip(offer,expected):
            valid.append(offer)
    return {"fuentesRecomendadas":sources,"ofertasQueCumplen":valid,
            "aviso":"Las fuentes son enlaces de consulta. No confirman plazas, tarifas ni disponibilidad en directo."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sp = parser.add_subparsers(dest="cmd",required=True)
    sp.add_parser("actualizar")
    p = sp.add_parser("buscar")
    p.add_argument("--categoria",choices=CATEGORIES,default="")
    p.add_argument("--zona",default="")
    p.add_argument("--entrada")
    p.add_argument("--salida")
    p.add_argument("--personas",type=int)
    p.add_argument("--max-eur",type=float)
    p.add_argument("--familia-numerosa",action="store_true")
    args = parser.parse_args()
    try:
        if args.cmd == "actualizar":
            d = refresh()
            print(json.dumps({"fuentes":len(d["fuentes"]),"recuento":d["recuento"],**d["catalogoEstatal"]},ensure_ascii=False))
        else:
            d = load(CATALOG)
            if not d:
                raise ValueError("No hay directorio publicado.")
            result = query(d,load(ROOT/"data/offers.json").get("offers",[]),category=args.categoria,
                zone=args.zona,start=args.entrada,end=args.salida,people=args.personas,budget=args.max_eur,
                family=args.familia_numerosa)
            print(json.dumps(result,ensure_ascii=False,indent=2))
    except (OSError,ValueError,TypeError,KeyError) as e:
        print("No se pudo completar; no se reemplazó el catálogo publicado ("+type(e).__name__+").",file=sys.stderr)
        if args.cmd == "buscar" and isinstance(e,ValueError):
            print(str(e),file=sys.stderr)
        return 1
    return 0


if __name__=="__main__":
    sys.exit(main())
