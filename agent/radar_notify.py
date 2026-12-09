"""Envía solo señales nuevas, ya registradas y compatibles con los filtros."""
import json
import os
from pathlib import Path
import sys
from telegram_report import get_filters, matches, norm, region_key, send_reports, ReportError


def select(rows, filters):
    if not filters:
        return []
    choices = [r for r in rows if r.get("signal") and matches(
        {**r["signal"], "title": r["title"], "camping": r["source"]}, filters)]
    pref_prov, pref_region = norm(filters["priorityProvince"]), region_key(filters["priorityRegion"])
    return sorted(choices, key=lambda r: (not pref_prov or norm(r["signal"]["province"]) != pref_prov,
                                           not pref_region or region_key(r["signal"]["region"]) != pref_region,
                                           -r["signal"].get("stars", 0)))


def main(path):
    rows = json.loads(Path(path).read_text(encoding="utf-8"))["discoveries"]
    if not rows:
        print("Sin nuevas alertas de ofertas.")
        return
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat.isascii() or not chat.isdecimal() or chat.startswith("0"):
        print("Radar sin chat principal vinculado: no envía alertas.")
        return
    found = select(rows, get_filters(token, chat))
    if not found:
        print("Sin ofertas nuevas que encajen con los filtros fijados.")
        return
    lines = ["🏕️ Campichollo · Oferta publicada",
             "Detectada en un canal oficial. Consulta en la fuente la vigencia, las condiciones y la disponibilidad."]
    lines += [f"• {i['source']}: {i['title']}\n{i['url']}" for i in found[:2]]
    if len(found)>2:
        lines.append("Más publicaciones para revisar: https://github.com/oskarvg25/campichollo/blob/main/data/discoveries.json")
    send_reports(token, chat, "\n\n".join(lines), os.environ.get("TELEGRAM_SECOND_CHAT", "").strip())


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except ReportError as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)
