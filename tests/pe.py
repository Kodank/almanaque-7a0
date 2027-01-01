#!/usr/bin/env python3
"""Confere o pé preferido aplicado sem alterar o f do 7a0."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(path: Path, pattern: str) -> dict:
    text = path.read_text(encoding="utf-8")
    match = re.search(pattern, text, re.S)
    if not match:
        raise SystemExit(f"não li {path}")
    return json.loads(match.group(1))


def main() -> int:
    overlay = json.loads((ROOT / "explorer" / "data" / "pe.js").read_text(encoding="utf-8")[len("window.S70P=") : -2])
    copa = load(ROOT / "explorer" / "data.js", r"window\.S70\s*=\s*(\{.*\})\s*;?\s*$")
    failures = []
    for player in copa["players"]:
        key = "|".join(["copa", player["i"], str(player["y"]), player["t"]])
        if player.get("f") and key in overlay:
            failures.append(f"sobrescreveu f do 7a0: {key}")
    oscar = [p for p in copa["players"] if p["i"] == "oscar" and p["y"] == 2014][0]
    oscar_2014 = overlay.get("copa|oscar|2014|BRA")
    if oscar_2014 and oscar_2014[1] == "base":
        failures.append("o meia Oscar de 2014 recebeu o pé do zagueiro")
    brasileirao = load(ROOT / "explorer" / "data" / "brasileirao.js", r'window\.S70C\["brasileirao"\]\s*=\s*(\{.*\})\s*;?\s*$')
    copied = overlay.get("brasileirao|oscar|1986|sao-paulo")
    if not copied or copied[0] != "destro" or copied[1] != "base":
        failures.append("o zagueiro Oscar do São Paulo não recebeu o pé da Copa")
    julio = overlay.get("brasileirao|julio-cesar|1982|guarani")
    if not julio or julio[0] != "canhoto" or julio[1] != "base":
        failures.append("o zagueiro Júlio César não recebeu o pé da Copa")
    for msg in failures:
        print("FALHA:", msg)
    if failures:
        return 1
    print("ok: pé da base aplicado sem mexer no f do 7a0")
    print("ok: overlay com", len(overlay), "aparições")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
