"""Informe privado de Campichollo por Telegram. Sin dependencias externas."""
import argparse
import hmac
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.request
import unicodedata
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo


class ReportError(Exception):
    pass


def api(token, method, data):
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
        raise ReportError("TELEGRAM_BOT_TOKEN no tiene el formato esperado.")
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=json.dumps(data).encode(), headers={"Content-Type": "application/json"},
    )
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=15) as response:
                result = json.load(response)
        except urllib.error.HTTPError as error:
            # 429 is an explicit refusal. Timeouts and 5xx are ambiguous:
            # a send may already have reached the chat, so do not repeat it.
            if error.code == 429 and attempt == 0:
                try:
                    details = json.load(error)
                    delay = details["parameters"]["retry_after"]
                except (ValueError, KeyError, TypeError, OSError):
                    delay = None
                if type(delay) is int and 0 <= delay <= 30:
                    print("Telegram pidió esperar; se reintentará esta operación una vez.")
                    time.sleep(delay + 1)
                    continue
            raise ReportError("Telegram rechazó la operación.") from None
        except Exception:
            raise ReportError("Telegram no confirmó el envío o la consulta. Revisa el bot y su configuración.") from None
        if not result.get("ok"):
            raise ReportError("Telegram rechazó la operación.")
        return result["result"]


def send(token, chat_id, message):
    if not re.fullmatch(r"[1-9][0-9]*", str(chat_id)):
        raise ReportError("TELEGRAM_CHAT_ID debe corresponder a un chat privado.")
    return api(token, "sendMessage", {
        "chat_id": int(chat_id), "text": message,
        "link_preview_options": {"is_disabled": True},
    })


def pair(token, code):
    code = code.strip()
    if len(code) < 20 or not re.fullmatch(r"[a-zA-Z0-9_-]+", code):
        raise ReportError("TELEGRAM_PAIRING_CODE debe tener al menos 20 caracteres válidos.")
    updates = api(token, "getUpdates", {"limit": 100, "allowed_updates": ["message"]})
    matches = set()
    commands = 0
    for item in updates:
        msg = item.get("message", {})
        chat = msg.get("chat", {})
        if chat.get("type") != "private":
            continue
        parts = msg.get("text", "").strip().split()
        if not parts or parts[0].lower().split("@", 1)[0] != "/enlazar":
            continue
        commands += 1
        if len(parts) == 2 and hmac.compare_digest(parts[1].encode(), code.encode()):
            matches.add(str(chat["id"]))
    if not commands:
        raise ReportError("El bot de TELEGRAM_BOT_TOKEN no tiene comandos /enlazar pendientes en chats privados.")
    if not matches:
        raise ReportError("El bot recibió /enlazar, pero ningún código coincide con TELEGRAM_PAIRING_CODE.")
    if len(matches) > 1:
        raise ReportError("Varios chats usaron el mismo código; genera otro privado.")
    chat_id = matches.pop()
    send(token, chat_id, f"Campichollo · Identificador de este chat: {chat_id}. "
         "Si es tu chat principal, guárdalo como TELEGRAM_CHAT_ID. Si es un chat adicional, "
         "sigue la guía del segundo destinatario sin reemplazar el chat principal.")


PREFIX = "/campichollo_filtros "
CATEGORIES = {"camping": "campings", "hotel": "hoteles", "vuelo": "vuelos", "otros": "otros"}
FILTER_TEXT = ("region", "province", "query", "priorityRegion", "priorityProvince")


def norm(value):
    return "".join(c for c in unicodedata.normalize("NFD", value or "")
                   if not unicodedata.combining(c)).strip().lower()


def region_key(value):
    value = norm(value)
    if "pais vasco" in value:
        return "euskadi"
    for aliases in (("cataluna", "catalunya"), ("galicia", "galiza"),
                    ("valencia", "comunitat valenciana", "comunidad valenciana"),
                    ("asturias", "principado de asturias"), ("navarra", "comunidad foral de navarra"),
                    ("madrid", "comunidad de madrid"), ("murcia", "region de murcia"),
                    ("baleares", "balears", "illes balears", "islas baleares"),
                    ("canarias", "islas canarias")):
        if value in aliases:
            return aliases[0]
    return value


def get_filters(token, chat_id):
    info = api(token, "getChat", {"chat_id": int(chat_id)})
    pin = info.get("pinned_message", {})
    body = pin.get("text", "")
    if (info.get("type") != "private" or str(info.get("id")) != chat_id
            or str(pin.get("from", {}).get("id")) != chat_id or not body.startswith(PREFIX)):
        return None
    try:
        f = json.loads(body[len(PREFIX):])
    except ValueError:
        return None
    if (not isinstance(f, dict) or type(f.get("familyOnly")) is not bool
            or not isinstance(f.get("category"), str) or f["category"] not in (*CATEGORIES, "")
            or any(not isinstance(f.get(k), str) or len(f[k]) > 120 for k in FILTER_TEXT)
            or not valid_trip_filters(f)):
        return None
    return f


def date_filter(value):
    if not isinstance(value, str) or value[:4] < "1900" or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def valid_trip_filters(f):
    start, end = f.get("travelStart"), f.get("travelEnd")
    people, max_budget = f.get("partySize"), f.get("maxBudget")
    return ((start in ("", None) or date_filter(start)) and (end in ("", None) or date_filter(end))
            and (not start or not end or start <= end)
            and (people is None or type(people) is int and 1 <= people <= 99)
            and (max_budget is None or type(max_budget) in (int, float)
                 and math.isfinite(max_budget) and 0 < max_budget <= 100_000_000
                 and abs(max_budget * 100 - round(max_budget * 100)) < 0.00001))


def matches_trip(o, f):
    start, end = f.get("travelStart"), f.get("travelEnd")
    people, budget = f.get("partySize"), f.get("maxBudget")
    if (start and o.get("travelStart") != start) or (end and o.get("travelEnd") != end):
        return False
    quoted = o.get("partySize")
    capacity = o.get("capacity")
    if people and quoted != people and not (o.get("category", "camping") in ("camping", "hotel")
            and type(capacity) is int and capacity >= people):
        return False
    if budget is not None:
        total = o.get("totalPrice")
        if (type(total) not in (int,float) or not 0 <= total <= budget or o.get("currency") != "EUR"
                or abs(total * 100 - round(total * 100)) >= 0.00001
                or type(quoted) is not int or quoted < 1 or people and quoted != people
                or not date_filter(o.get("travelStart")) or not date_filter(o.get("travelEnd"))
                or o["travelStart"] > o["travelEnd"]):
            return False
    return True


def matches(o, f):
    return (matches_trip(o, f) and (not f["region"] or region_key(f["region"]) == region_key(o.get("region")))
            and (not f["province"] or norm(f["province"]) == norm(o.get("province")))
            and (not f["category"] or f["category"] == o.get("category", "camping"))
            and (not f["familyOnly"] or o.get("familyDiscount") is True)
            and (not f["query"] or norm(f["query"]) in norm(" ".join(
                o.get(k, "") or "" for k in ("title", "camping", "province", "description")))))


def report(data, now, failed=False, filters=None):
    heading = "🏕️ Campichollo · " + now.astimezone(ZoneInfo("Europe/Madrid")).strftime("%d/%m/%Y")
    if failed:
        return heading + "\nNo se pudo completar o publicar la revisión de hoy. No puedo confirmar si hay novedades; la app conserva el último catálogo publicado."
    run = data["reports"]["lastRun"]
    events = [i for i in data.get("events", []) if i.get("date") == run["at"]
              and (i.get("type") == "new" or i.get("type") == "price_drop" and i.get("percent", 0) >= 10)]
    lines = [heading]
    if filters is None:
        active, new, drops = (run[k] for k in ("activeOffers", "newOffers", "priceDrops"))
        priority_province, priority_region = "bizkaia", "euskadi"
    else:
        f = filters
        offers = {o["id"] for o in data.get("offers", []) if matches(o, f)}
        events = [e for e in events if e.get("offerId") in offers]
        active, new, drops = len(offers), sum(e["type"] == "new" for e in events), sum(e["type"] == "price_drop" for e in events)
        priority_province, priority_region = norm(f["priorityProvince"]), region_key(f["priorityRegion"])
        zone = " / ".join(i for i in (f["region"], f["province"]) if i) or "Toda España"
        details = [zone, CATEGORIES.get(f["category"], "todos los tipos")]
        if f["familyOnly"]:
            details.append("solo familia numerosa")
        if f["query"]:
            details.append(f"búsqueda: {f['query']}")
        if f.get("travelStart") or f.get("travelEnd"):
            details.append("viaje: " + (f.get("travelStart") or "…") + " a " + (f.get("travelEnd") or "…"))
        if f.get("partySize"):
            details.append(f"{f['partySize']} personas")
        if f.get("maxBudget") is not None:
            details.append(f"hasta {f['maxBudget']:g} € en total")
        lines.append("Filtros: " + " · ".join(details))
        if not active and (f.get("travelStart") or f.get("travelEnd") or f.get("maxBudget") is not None):
            lines.append("Se excluyen las ofertas sin fechas o precio total comprobables para esos filtros.")
    lines += [f"Ofertas activas en el catálogo: {active}.", f"Nuevas: {new} · Bajadas ≥10 %: {drops}."]
    if not new and not drops:
        lines.append("Sin novedades detectadas en las fuentes disponibles.")
    if not run["providersConfigured"]:
        lines.append("Aún no hay una fuente autorizada de precios en directo; este informe no descarta cambios en webs comerciales.")
    if run.get("providerErrors"):
        lines.append(f"Fuentes con error: {len(run['providerErrors'])}. La revisión fue parcial.")
    events.sort(key=lambda i: (not priority_province or norm(i.get("province")) != priority_province,
                               not priority_region or region_key(i.get("region")) != priority_region,
                               i.get("type") != "price_drop"))
    for i in events[:8]:
        tag = "Nueva" if i["type"] == "new" else f"-{i['percent']:g} %"
        title = " ".join(i["title"].split())[:130]
        province = " ".join(i["province"].split())[:60]
        lines.append(f"• {tag}: {title} ({province})")
    if len(events) > 8:
        lines.append(f"Y {len(events)-8} más en el catálogo.")
    return "\n".join(lines)


def full_catalogue(summary, data, filters):
    matches_now = [o for o in data.get("offers", []) if matches(o, filters)]
    prov, region = norm(filters["priorityProvince"]), region_key(filters["priorityRegion"])
    matches_now.sort(key=lambda o: (not prov or norm(o.get("province")) != prov,
                                    not region or region_key(o.get("region")) != region,
                                    -(o.get("stars") or 0), o.get("province", ""),
                                    o.get("camping", "")))
    if not matches_now:
        return [summary]
    pages = []
    page = summary + "\n\nTodas las ofertas vigentes que encajan:"
    for n, o in enumerate(matches_now, 1):
        name = " ".join((o.get("camping") or "").split())[:110]
        key = " ".join(o["title"].split())[:185]
        sub = [v for v in [o.get("province"), f"{o['stars']}★" if o.get("stars") else None,
                            f"{o['capacity']} plazas" if o.get("capacity") else None,
                            f"{o['totalPrice']:g} € en total" if o.get("totalPrice") is not None else None] if v]
        segment = f"\n\n{n}. {name}: {key}\n" + " · ".join(sub) + "\n" + o["url"]
        if len((page + segment).encode("utf-16-le")) // 2 > 3650:
            pages.append(page)
            page = "🏕️ Campichollo · continuación"
        page += segment
    pages.append(page)
    return pages


def send_reports(token, primary, message, secondary=""):
    messages = [message] if isinstance(message, str) else message
    for part in messages:
        send(token, primary, part)
    print("Telegram confirmó el envío al chat principal.")
    if not secondary:
        return
    config = re.fullmatch(r"@([A-Za-z0-9_]{5,32}):([1-9][0-9]*)", secondary)
    if not config:
        raise ReportError("TELEGRAM_SECOND_CHAT debe tener el formato @usuario:número.")
    username, chat_id = config.groups()
    if chat_id == primary:
        print("El destinatario adicional ya es el principal; no se duplicó el envío.")
        return
    try:
        info = api(token, "getChat", {"chat_id": int(chat_id)})
    except ReportError:
        raise ReportError("No se pudo verificar el chat adicional; el principal ya recibió el informe.") from None
    if (str(info.get("id")) != chat_id or info.get("type") != "private"
            or (info.get("username") or "").lower() != username.lower()):
        raise ReportError("El chat adicional no coincide con el usuario indicado; no se le envió nada.")
    try:
        for part in messages:
            send(token, chat_id, part)
    except ReportError:
        raise ReportError("Telegram no confirmó el envío adicional; el principal sí se envió.") from None
    print("Telegram confirmó el envío al chat adicional.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pair", action="store_true")
    parser.add_argument("--failed", action="store_true")
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    try:
        if args.pair:
            pair(token, os.environ.get("TELEGRAM_PAIRING_CODE", ""))
        else:
            if not args.preview and not (token and chat):
                raise ReportError("Informe no enviado: falta TELEGRAM_BOT_TOKEN o TELEGRAM_CHAT_ID.")
            data = {} if args.failed else json.loads((Path(__file__).resolve().parents[1] / "data/offers.json").read_text())
            now = datetime.now(ZoneInfo("Europe/Madrid"))
            filters = None
            if not (args.preview or args.failed):
                if not re.fullmatch(r"[1-9][0-9]*", chat):
                    raise ReportError("TELEGRAM_CHAT_ID debe corresponder a un chat privado.")
                filters = get_filters(token, chat)
            if args.preview or args.failed:
                message = report(data, now, args.failed, filters)
            else:
                fixed = filters is not None
                if not fixed:
                    filters = {**{k:"" for k in FILTER_TEXT}, "category":"", "familyOnly":False}
                summary = report(data, now, filters=filters)
                if not fixed:
                    summary = summary.replace("Filtros: Toda España · todos los tipos",
                        "Sin filtros fijados: catálogo de toda España. Puedes fijar tu selección desde la app.",1)
                message = full_catalogue(summary, data, filters)
                count = sum(matches(o, filters) for o in data.get("offers", []))
                print(f"Informe completo preparado: {count} ofertas. Filtros fijados: {'sí' if fixed else 'no'}.")
            if args.preview:
                print(message)
            else:
                secondary = os.environ.get("TELEGRAM_SECOND_CHAT", "").strip()
                send_reports(token, chat, message, secondary)
        if not args.preview:
            print("Telegram confirmó el envío.")
    except ReportError as e:
        print(str(e), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
