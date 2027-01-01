#!/usr/bin/env python3
"""Baixa o escudo atual de cada clube pela Wikipédia e pelo Wikidata.

Não acessa o 7a0. Grava miniaturas em explorer/escudos/ e a origem em
scripts/escudos.csv. Clube sem escudo confiável fica para o distintivo.

  python3 scripts/buscar_escudos.py brasileirao
"""
from __future__ import annotations

import csv
import json
import sys
import re
import time
import urllib.parse
import urllib.request
from io import BytesIO
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
TITLES = ROOT / "scripts" / "clubes-wikipedia.json"
OUT_DIR = ROOT / "explorer" / "escudos"
CSV_PATH = ROOT / "scripts" / "escudos.csv"
UA = "Almanaque7a0/1.0 (https://github.com/Kodank/almanaque-7a0; escudos dos clubes)"
DELAY = 0.12
LOGO_HINT = re.compile(r"logo|crest|escudo|badge|wappen|stemma|coat|shield|insigna", re.I)
NOT_LOGO = re.compile(r"stadium|estadio|estádio|kit|camis|jersey|uniforme|shirt|photo|foto", re.I)


def api(host: str, params: dict) -> dict:
    query = urllib.parse.urlencode({**params, "format": "json", "formatversion": "2"})
    url = f"https://{host}/w/api.php?{query}"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=40) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            time.sleep(DELAY)
            return data
        except Exception:
            time.sleep(1.2 * (attempt + 1))
    return {}


def download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=40) as resp:
        data = resp.read()
    time.sleep(DELAY)
    return data


def page_wikidata(lang: str, title: str) -> tuple[str, str]:
    data = api(f"{lang}.wikipedia.org", {
        "action": "query",
        "prop": "pageprops|info",
        "titles": title,
        "redirects": 1,
    })
    pages = ((data.get("query") or {}).get("pages") or [])
    if not pages or pages[0].get("missing"):
        return "", ""
    page = pages[0]
    qid = (page.get("pageprops") or {}).get("wikibase_item") or ""
    return qid, page.get("title") or title


def wikidata_logo(qid: str) -> str:
    if not qid:
        return ""
    data = api("www.wikidata.org", {
        "action": "wbgetentities",
        "ids": qid,
        "props": "claims",
    })
    claims = (((data.get("entities") or {}).get(qid) or {}).get("claims") or {})
    logos = claims.get("P154") or []
    for claim in logos:
        value = (((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value"))
        if isinstance(value, str) and value:
            return value
    return ""


def infobox_image(lang: str, title: str) -> str:
    data = api(f"{lang}.wikipedia.org", {
        "action": "parse",
        "page": title,
        "prop": "wikitext",
        "redirects": 1,
    })
    text = ((data.get("parse") or {}).get("wikitext") or "")
    if isinstance(text, dict):
        text = text.get("*") or ""
    # A imagem do escudo fica na primeira infobox, não no restante do artigo.
    start = text.find("{{")
    if start >= 0:
        text = text[start:start + 2500]
    # Alguns clubes, como o Vasco, guardam a infobox num modelo próprio.
    nested = re.search(r"\{\{\s*(Info/[^}|]+)", text, re.I)
    if nested and nested.group(1).strip().lower() not in {"info/clube de futebol"} and "| img" not in text[:1200].lower() and "|imagem" not in text[:1200].lower():
        nested_data = api(f"{lang}.wikipedia.org", {
            "action": "parse",
            "page": "Predefinição:" + nested.group(1).strip(),
            "prop": "wikitext",
            "redirects": 1,
        })
        nested_text = ((nested_data.get("parse") or {}).get("wikitext") or "")
        if isinstance(nested_text, str) and nested_text:
            text = nested_text
    for field in ("imagem", "img", "image", "logo", "escudo", "image_logo", "wappen", "imagen", "imagen principal"):
        match = re.search(r"\|\s*" + field + r"\s*=\s*([^\n|}{]+)", text, re.I)
        if not match:
            continue
        name = match.group(1).strip()
        name = re.sub(r"^\[\[(?:File|Ficheiro|Archivo|Datei|Fichier|Imagem):", "", name, flags=re.I)
        name = re.sub(r"^(?:File|Ficheiro|Archivo|Datei|Fichier|Imagem):", "", name, flags=re.I)
        name = name.split("|", 1)[0].strip().rstrip("]")
        if name and not NOT_LOGO.search(name) and not re.search(r"años|anos 40|1925|1947|histór", name, re.I) and re.search(r"\.(svg|png|jpg|jpeg|webp|gif)$", name, re.I):
            return name
    return ""


def commons_thumb(filename: str) -> dict:
    data = api("commons.wikimedia.org", {
        "action": "query",
        "titles": "File:" + filename,
        "prop": "imageinfo",
        "iiprop": "url|extmetadata",
        "iiurlwidth": 64,
    })
    pages = ((data.get("query") or {}).get("pages") or [])
    if not pages or pages[0].get("missing"):
        # o arquivo pode estar só na wiki local
        return {}
    info = ((pages[0].get("imageinfo") or [{}])[0])
    meta = info.get("extmetadata") or {}
    def meta_val(key: str) -> str:
        return re.sub("<[^>]+>", "", str((meta.get(key) or {}).get("value") or "")).strip()
    return {
        "thumb": info.get("thumburl") or info.get("url") or "",
        "file_url": info.get("descriptionurl") or info.get("url") or "",
        "license": meta_val("LicenseShortName") or meta_val("UsageTerms"),
        "author": meta_val("Artist") or meta_val("Credit"),
    }


def crest_problem(raw: bytes, filename: str) -> str:
    if re.search(r"\.jpe?g$", filename, re.I):
        return "foto"
    image = Image.open(BytesIO(raw)).convert("RGBA")
    pixels = list(image.getdata())
    if not pixels:
        return "vazia"
    transparent = sum(1 for pixel in pixels if pixel[3] < 16) / len(pixels)
    colors = set()
    for red, green, blue, alpha in pixels:
        if alpha < 16:
            continue
        colors.add((red // 16, green // 16, blue // 16))
    if transparent < 0.04:
        return "fundo não transparente"
    if len(colors) > 250 and transparent < 0.12:
        return "foto"
    if len(colors) > 480 and transparent < 0.25:
        return "cores demais"
    return ""


def save_webp(raw: bytes, dest: Path) -> None:
    image = Image.open(BytesIO(raw)).convert("RGBA")
    image.thumbnail((64, 64))
    canvas = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    canvas.paste(image, ((64 - image.width) // 2, (64 - image.height) // 2), image)
    canvas.save(dest, "WEBP", quality=82, method=6)


def clubs(comp: str) -> list[dict]:
    text = (ROOT / "explorer" / "data" / f"{comp}.js").read_text(encoding="utf-8")
    data = json.loads(re.search(r'window\.S70C\["%s"\]\s*=\s*(\{.*\})\s*;?\s*$' % comp, text, re.S).group(1))
    return sorted(data["teams"], key=lambda team: team["c"])


def main() -> int:
    comp = sys.argv[1] if len(sys.argv) > 1 else "brasileirao"
    titles = json.loads(TITLES.read_text(encoding="utf-8"))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    ok = 0
    for team in clubs(comp):
        code = team["c"]
        if (OUT_DIR / f"{code}.webp").exists():
            print(code, "reaproveitado", flush=True)
            continue
        spec = titles.get(code) or {}
        lang = spec.get("lang") or "en"
        title = spec.get("title") or team.get("pt") or code
        qid, resolved = page_wikidata(lang, title)
        candidates = []
        logo = wikidata_logo(qid)
        if logo:
            candidates.append((logo, "wikidata"))
        infobox = infobox_image(lang, resolved or title)
        if infobox and infobox not in {item[0] for item in candidates}:
            candidates.append((infobox, "infobox"))
        dest = OUT_DIR / f"{code}.webp"
        row = {
            "clube": code,
            "nome": team.get("pt") or code,
            "arquivo": "",
            "url": "",
            "licenca": "",
            "autor": "",
            "fonte": "",
            "pagina": f"https://{lang}.wikipedia.org/wiki/" + urllib.parse.quote((resolved or title).replace(" ", "_")),
        }
        rejected = []
        for filename, source in candidates:
            if NOT_LOGO.search(filename):
                rejected.append(filename + " não é escudo")
                continue
            info = commons_thumb(filename)
            if not info.get("thumb"):
                local = api(f"{lang}.wikipedia.org", {
                    "action": "query",
                    "titles": "File:" + filename,
                    "prop": "imageinfo",
                    "iiprop": "url|extmetadata",
                    "iiurlwidth": 64,
                })
                pages = ((local.get("query") or {}).get("pages") or [])
                if pages and not pages[0].get("missing"):
                    image = ((pages[0].get("imageinfo") or [{}])[0])
                    meta = image.get("extmetadata") or {}
                    info = {
                        "thumb": image.get("thumburl") or image.get("url") or "",
                        "file_url": image.get("descriptionurl") or "",
                        "license": re.sub("<[^>]+>", "", str((meta.get("LicenseShortName") or {}).get("value") or "")),
                        "author": re.sub("<[^>]+>", "", str((meta.get("Artist") or {}).get("value") or "")),
                    }
            if not info.get("thumb"):
                rejected.append(filename + " sem arquivo")
                continue
            try:
                raw = download(info["thumb"])
                problem = crest_problem(raw, filename)
                if problem:
                    rejected.append(filename + " " + problem)
                    continue
                save_webp(raw, dest)
                row.update({
                    "arquivo": f"explorer/escudos/{code}.webp",
                    "url": info.get("file_url") or info["thumb"],
                    "licenca": info.get("license") or "",
                    "autor": info.get("author") or "",
                    "fonte": source,
                })
                ok += 1
                break
            except Exception as exc:
                rejected.append(str(exc))
        if not row["arquivo"] and rejected:
            row["fonte"] = "rejeitado: " + "; ".join(rejected)
        rows.append(row)
        print(code, row["fonte"] or "sem escudo", flush=True)

    existing = []
    if CSV_PATH.exists():
        with CSV_PATH.open(encoding="utf-8", newline="") as handle:
            existing = [row for row in csv.DictReader(handle) if row.get("clube") not in {item["clube"] for item in rows}]
    merged = existing + rows
    with CSV_PATH.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(merged)
    print(f"escudos {ok} de {len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
