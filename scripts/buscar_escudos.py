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
NOT_LOGO = re.compile(r"stadium|estadio|estádio|kit|camis|jersey|uniforme|shirt|photo|foto|flag of|text logo|wordmark|logotipo|freundschaft|fußball|fussball| by ", re.I)
LANG_ORDER = ("pt", "en", "es", "de")
COLOR_WORDS = {
    "vermelho": "#C8102E", "roja": "#C8102E", "rojo": "#C8102E", "red": "#C8102E", "rubro": "#C8102E",
    "sky blue": "#6CABDD", "azul celeste": "#6CB4EE", "azul": "#1D4E89", "blue": "#1D4E89", "celeste": "#6CB4EE",
    "verde": "#1B7A3A", "green": "#1B7A3A",
    "amarelo": "#F5C518", "amarillo": "#F5C518", "yellow": "#F5C518", "oro": "#D4A017", "gold": "#D4A017",
    "preto": "#1A1A1A", "negro": "#1A1A1A", "black": "#1A1A1A",
    "branco": "#F4F1EA", "blanco": "#F4F1EA", "white": "#F4F1EA",
    "laranja": "#E36C09", "naranja": "#E36C09", "orange": "#E36C09",
    "grená": "#7A1F2B", "granate": "#7A1F2B", "bordo": "#7A1F2B",
    "roxo": "#5B2C6F", "violeta": "#5B2C6F", "purple": "#5B2C6F",
}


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


def is_disambiguation(lang: str, title: str) -> bool:
    data = api(f"{lang}.wikipedia.org", {
        "action": "query",
        "prop": "pageprops",
        "titles": title,
        "redirects": 1,
    })
    pages = ((data.get("query") or {}).get("pages") or [])
    if not pages or pages[0].get("missing"):
        return False
    props = pages[0].get("pageprops") or {}
    return "disambiguation" in props


def lang_titles(lang: str, title: str) -> dict[str, str]:
    found = {lang: title}
    data = api(f"{lang}.wikipedia.org", {
        "action": "query",
        "prop": "langlinks",
        "titles": title,
        "lllimit": 40,
        "redirects": 1,
    })
    pages = ((data.get("query") or {}).get("pages") or [])
    if pages and not pages[0].get("missing"):
        found[lang] = pages[0].get("title") or title
        for link in pages[0].get("langlinks") or []:
            code = link.get("lang") or ""
            if code in LANG_ORDER and link.get("title"):
                found[code] = link["title"]
    return found


def wiki_thumb(lang: str, filename: str) -> dict:
    data = api(f"{lang}.wikipedia.org", {
        "action": "query",
        "titles": "File:" + filename,
        "prop": "imageinfo",
        "iiprop": "url|extmetadata",
        "iiurlwidth": 64,
    })
    pages = ((data.get("query") or {}).get("pages") or [])
    if not pages:
        return {}
    image = ((pages[0].get("imageinfo") or [{}])[0])
    thumb = image.get("thumburl") or image.get("url") or ""
    # Arquivo do Commons aparece como ausente na wiki local, mas a miniatura vem mesmo assim.
    if not thumb:
        return {}
    meta = image.get("extmetadata") or {}
    return {
        "thumb": thumb,
        "file_url": image.get("descriptionurl") or "",
        "license": re.sub("<[^>]+>", "", str((meta.get("LicenseShortName") or {}).get("value") or "")),
        "author": re.sub("<[^>]+>", "", str((meta.get("Artist") or {}).get("value") or "")),
    }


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


def knock_out_edge(image: Image.Image) -> Image.Image:
    image = image.convert("RGBA")
    width, height = image.size
    pixels = image.load()
    samples = []
    for x in range(0, width, max(1, width // 24)):
        samples.append(pixels[x, 0])
        samples.append(pixels[x, height - 1])
    opaque = [color for color in samples if color[3] > 200]
    if len(opaque) < max(4, len(samples) // 3):
        return image
    buckets: dict[tuple[int, int, int], int] = {}
    for red, green, blue, _alpha in opaque:
        key = (red // 8, green // 8, blue // 8)
        buckets[key] = buckets.get(key, 0) + 1
    key, count = max(buckets.items(), key=lambda item: item[1])
    if count < len(opaque) * 0.7:
        return image
    target = (key[0] * 8 + 4, key[1] * 8 + 4, key[2] * 8 + 4)

    def close(color: tuple[int, int, int, int]) -> bool:
        return color[3] > 200 and abs(color[0] - target[0]) < 28 and abs(color[1] - target[1]) < 28 and abs(color[2] - target[2]) < 28

    seen = set()
    stack = [(x, 0) for x in range(width)] + [(x, height - 1) for x in range(width)]
    stack += [(0, y) for y in range(height)] + [(width - 1, y) for y in range(height)]
    while stack:
        x, y = stack.pop()
        if (x, y) in seen or not (0 <= x < width and 0 <= y < height):
            continue
        seen.add((x, y))
        if not close(pixels[x, y]):
            continue
        pixels[x, y] = (0, 0, 0, 0)
        stack.extend(((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))
    return image


def prepare_image(raw: bytes) -> Image.Image:
    image = Image.open(BytesIO(raw)).convert("RGBA")
    pixels = list(image.getdata())
    transparent = sum(1 for pixel in pixels if pixel[3] < 16) / max(1, len(pixels))
    if transparent < 0.04:
        image = knock_out_edge(image)
    bbox = image.getbbox()
    if bbox:
        image = image.crop(bbox)
    return image


def crest_problem(raw: bytes, filename: str) -> str:
    if re.search(r"\.jpe?g$", filename, re.I):
        return "foto"
    image = prepare_image(raw)
    pixels = list(image.getdata())
    if not pixels:
        return "vazia"
    transparent = sum(1 for pixel in pixels if pixel[3] < 16) / len(pixels)
    colors = set()
    for red, green, blue, alpha in pixels:
        if alpha < 16:
            continue
        colors.add((red // 16, green // 16, blue // 16))
    bbox = image.getbbox()
    if bbox:
        width, height = bbox[2] - bbox[0], bbox[3] - bbox[1]
        if height and width / height >= 2.4:
            return "logotipo horizontal"
    # Escudo geométrico, como o losango do Hamburger SV, pode ter o fundo da própria cor.
    if transparent < 0.04 and len(colors) > 90:
        return "fundo não transparente"
    # Escudo ilustrado, como o do Huddersfield, tem muitas cores e ainda assim fundo vazado.
    if len(colors) > 250 and transparent < 0.08:
        return "foto"
    if len(colors) > 520 and transparent < 0.20:
        return "cores demais"
    return ""


def save_webp(raw: bytes, dest: Path) -> None:
    image = prepare_image(raw)
    image.thumbnail((64, 64))
    canvas = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    canvas.paste(image, ((64 - image.width) // 2, (64 - image.height) // 2), image)
    canvas.save(dest, "WEBP", quality=82, method=6)


def page_wikitext(lang: str, title: str) -> str:
    data = api(f"{lang}.wikipedia.org", {
        "action": "parse",
        "page": title,
        "prop": "wikitext",
        "redirects": 1,
    })
    text = ((data.get("parse") or {}).get("wikitext") or "")
    if isinstance(text, dict):
        text = text.get("*") or ""
    return text if isinstance(text, str) else ""


def club_colors(lang: str, title: str) -> list[str]:
    text = page_wikitext(lang, title)
    found: list[str] = []

    def add(value: str) -> None:
        value = value.upper()
        if value not in found:
            found.append(value)

    for match in re.finditer(r"\|\s*(?:colou?rs?|cores|colores)\s*=\s*([^\n]+)", text[:5000], re.I):
        for hex_match in re.finditer(r"#?([0-9A-Fa-f]{6})", match.group(1)):
            add("#" + hex_match.group(1))
        if len(found) >= 2:
            return found
    best: list[str] = []
    best_score = -1
    words = sorted(COLOR_WORDS, key=len, reverse=True)
    plain = re.sub(r"<[^>]+>", " ", text)
    plain = re.sub(r"\{\{[^{}]{0,400}\}\}", " ", plain)
    for sentence in re.split(r"(?<=[\.\!\?])\s+", plain):
        snippet = sentence.lower()
        if "style=" in snippet or "background" in snippet:
            continue
        if not re.search(r"\b(?:cores|colours|colors|colores|color of the shirt|cor da camisa)\b", snippet):
            continue
        hits = []
        for word in words:
            for found_word in re.finditer(r"\b" + re.escape(word) + r"\b", snippet):
                hits.append((found_word.start(), COLOR_WORDS[word]))
        hits.sort()
        picked = []
        for _pos, color in hits:
            if color not in picked:
                picked.append(color)
        if not picked:
            continue
        score = 0
        if re.search(r"home colou?rs?|cores (?:do clube|principais)|colores", snippet):
            score += 3
        if re.search(r"present|current|atuais|actual|today|home", snippet):
            score += 2
        if re.search(r"original|formerly|antiga|primeiro|away", snippet):
            score -= 2
        if score > best_score:
            best = picked[:2]
            best_score = score
    kits = []
    home = ""
    for match in re.finditer(r"\|\s*body([123])\s*=\s*([0-9A-Fa-f]{6})", text):
        color = "#" + match.group(2).upper()
        kits.append(color)
        if match.group(1) == "1" and not home:
            home = color
    if home and home not in {"#FFFFFF", "#000000", "#F4F1EA", "#FFFFFE", "#111111"}:
        add(home)
        for color in best:
            add(color)
        return found[:2]
    for color in best:
        add(color)
    if len(found) >= 2:
        return found
    for color in kits:
        add(color)
        if len(found) >= 2:
            break
    return found[:2]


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
        if is_disambiguation(lang, title):
            title = team.get("pt") or title
        qid, resolved = page_wikidata(lang, title)
        articles = lang_titles(lang, resolved or title)
        order = []
        for code_lang in (lang, *LANG_ORDER):
            if code_lang not in order and articles.get(code_lang):
                order.append(code_lang)
        candidates = []
        # A infobox mostra o escudo atual do clube. O Wikidata às vezes aponta
        # para o emblema antigo do clube esportivo, como o TSV Bayer Leverkusen.
        for code_lang in order:
            infobox = infobox_image(code_lang, articles[code_lang])
            if infobox and infobox not in {item[0] for item in candidates}:
                candidates.append((infobox, "infobox-" + code_lang, code_lang))
        logo = wikidata_logo(qid)
        if logo and logo not in {item[0] for item in candidates}:
            candidates.append((logo, "wikidata", lang))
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
        for filename, source, file_lang in candidates:
            if NOT_LOGO.search(filename):
                rejected.append(filename + " não é escudo")
                continue
            info = commons_thumb(filename)
            if not info.get("thumb"):
                for try_lang in (file_lang, *order):
                    info = wiki_thumb(try_lang, filename)
                    if info.get("thumb"):
                        break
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
    fields = ["clube", "nome", "arquivo", "url", "licenca", "autor", "fonte", "pagina"]
    with CSV_PATH.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(merged)
    print(f"escudos {ok} de {len(rows)}")
    write_flags()
    write_colors(titles)
    return 0


def write_flags() -> None:
    dest = ROOT / "explorer" / "data" / "escudos.js"
    current = dest.read_text(encoding="utf-8") if dest.exists() else "window.S70E={};\n"
    match = re.search(r"window\.S70E=(\{.*?\});", current)
    flags = json.loads(match.group(1)) if match else {}
    for comp in ("brasileirao", "libertadores", "champions-league", "premier-league", "la-liga", "bundesliga", "liga-argentina"):
        for team in clubs(comp):
            flags[team["c"]] = 1 if (OUT_DIR / f"{team['c']}.webp").exists() else 0
    lines = [line for line in current.splitlines() if not line.startswith("window.S70E=")]
    lines.insert(0, "window.S70E=" + json.dumps(flags, ensure_ascii=False, separators=(",", ":")) + ";")
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_colors(titles: dict) -> None:
    colors = {}
    codes = set()
    for comp in ("brasileirao", "libertadores", "champions-league", "premier-league", "la-liga", "bundesliga", "liga-argentina"):
        for team in clubs(comp):
            codes.add(team["c"])
    for code in sorted(codes):
        if (OUT_DIR / f"{code}.webp").exists():
            continue
        spec = titles.get(code) or {}
        lang = spec.get("lang") or "en"
        title = spec.get("title") or code
        found = club_colors(lang, title)
        if not found:
            articles = lang_titles(lang, title)
            for code_lang in LANG_ORDER:
                if articles.get(code_lang):
                    found = club_colors(code_lang, articles[code_lang])
                    if found:
                        break
        colors[code] = found or ["#5C5648"]
        print(code, "cores", " ".join(colors[code]), flush=True)
    dest = ROOT / "explorer" / "data" / "escudos.js"
    current = dest.read_text(encoding="utf-8") if dest.exists() else "window.S70E={};\n"
    lines = [line for line in current.splitlines() if not line.startswith("window.S70K=")]
    lines.append("window.S70K=" + json.dumps(colors, ensure_ascii=False, separators=(",", ":")) + ";")
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
