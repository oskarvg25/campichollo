"""Directorio de campings, separado de las ofertas y de las plazas por unidad."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
from io import StringIO
import json
from pathlib import Path
import re
from urllib.parse import urlencode
from urllib.request import build_opener, Request
from update import NoRedirect, write, DIRECTORY, DIRECTORY_INFO

ROOT = Path(__file__).resolve().parents[1]
CAT = "https://analisi.transparenciacatalunya.cat/Turisme/Establiments-d-allotjament-tur-stic-inscrits-al-Re/t2h3-cgys"
NAV = "https://datos.gob.es/es/catalogo/a15002917-campamentos-de-turismo-campings-en-activo-del-registro-de-turismo-de-navarra1"
VAL = "https://datos.gob.es/es/catalogo/a10002983-datos-de-turismo-sobre-campings-en-la-comunitat-valenciana"
SOURCE = {
    "Cataluña": (CAT, "https://analisi.transparenciacatalunya.cat/resource/t2h3-cgys.json?" + urlencode({
        "$select": "n_mero_inscripci,r_tol,municipi,prov_ncia,categoria",
        "$where": "tipus_establiment = 'Càmpings' and estat = 'Alta'",
        "$limit": 2000, "$order": "n_mero_inscripci"})),
    "Navarra": (NAV, "https://datosabiertos.navarra.es/datastore/dump/a002e254-9d53-41f1-be6d-5d884cf64443?format=json&bom=True"),
    "Comunitat Valenciana": (VAL, "https://dadesobertes.gva.es/dataset/aef08ab5-c480-46aa-a99b-8d4ab7a1e49e/resource/fd47e816-1c56-49fa-a931-0d64756be3e2/download/lista-de-campings.csv"),
    "Euskadi": (DIRECTORY_INFO, DIRECTORY),
}


def star_value(v):
    label = str(v).strip().lower()
    m = re.fullmatch(r"([1-5])\s+(?:estrellas?|estrelles?)", label)
    if m:
        return int(m.group(1))
    return {"tres estrellas": 3, "cuatro estrellas": 4, "cinco estrellas": 5}.get(label)


def rows(raw, region):
    if region == "Comunitat Valenciana":
        try:
            txt = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            txt = raw.decode("cp1252")
        for r in csv.DictReader(StringIO(txt), delimiter=";"):
            if r["estado"].strip().upper() == "ACTIVO":
                yield r["signatura"], r["nombre"], r["municipio"], r["provincia"].title(), r["categoria"]
        return
    d = json.loads(raw.decode("utf-8-sig"))
    if region == "Cataluña":
        for r in d:
            yield r["n_mero_inscripci"], r["r_tol"], r["municipi"], r["prov_ncia"], r["categoria"]
    elif region == "Navarra":
        fields = [f["id"] for f in d["fields"]]
        for values in d["records"]:
            r = dict(zip(fields, values))
            if r["MODALIDAD"] == "Camping":
                yield r["COD_INSCRIPCION"], r["NOMBRE"], r["MUNICIPIO"], "Navarra", r["CATEGORIA"]
    elif region == "Euskadi":
        labels = {"P": "Primera", "S": "Segunda", "T": "Tercera", "L": "Lujo"}
        for r in d:
            if str(r.get("lodgingType")).strip().casefold() == "campings":
                yield r["signatura"], r["documentName"], r["municipality"], r["territory"], labels.get(r.get("category"), "Sin categoría")


def fetch(url):
    req = Request(url, headers={"User-Agent": "Campichollo/1.1 (+https://github.com/oskarvg25/campichollo)"})
    with build_opener(NoRedirect()).open(req, timeout=18) as res:
        data = res.read(1024 * 1024 + 1)
    if len(data) > 1024 * 1024:
        raise ValueError("Registro demasiado grande")
    return data


def index(path, fetcher=fetch):
    path = Path(path)
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    by_region = old.get("campingsByRegion", {})

    def read_source(item):
        region, (url, endpoint) = item
        result = {}
        try:
            observed = 0
            for ref, name, town, prov, cat in rows(fetcher(endpoint), region):
                if not all(isinstance(s, str) and s.strip() for s in (ref,name,town,prov,cat)):
                    continue
                observed += 1
                star = star_value(cat)
                if star not in (3, 4, 5) and region != "Euskadi":
                    continue
                result[ref] = {"registrationId":ref,"name":name.strip(),"municipality":town.strip(),
                               "province":prov.strip(),"stars":star,"officialCategory":cat.strip()}
            if not observed:
                raise ValueError("Registro sin datos")
            return region, {"source":url,"status":"ok"}, list(result.values())
        except (OSError, ValueError, KeyError, TypeError) as error:
            return region, {"source":url,"status":"error","type":type(error).__name__}, by_region.get(region, [])

    state, listings = {}, {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for reg, info, found in pool.map(read_source, SOURCE.items()):
            state[reg] = info
            listings[reg] = sorted(found,key=lambda r: (r["province"] != "Tarragona", -(r["stars"] or 0), r["province"], r["name"]))
            print(reg, info["status"], len(found), dict(Counter(x["stars"] for x in found)))
    rev = {"version":1,"sources":state,"campingsByRegion":listings}
    if rev != old:
        write(path, rev)
    return rev


if __name__ == "__main__":
    index(ROOT / "data/campings-prioritarios.json")
