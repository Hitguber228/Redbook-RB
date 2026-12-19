"""
Идемпотентная биологическая калибровка phenology_months для всех 515 видов
в redbook.db и scripts/full_redbook_species.json.
"""

import json
import os
import re
import sqlite3
from collections import Counter
from typing import Dict, List


ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DB_PATH = os.path.join(ROOT_DIR, "redbook.db")
JSON_PATH = os.path.join(ROOT_DIR, "scripts", "full_redbook_species.json")


def rng(a: int, b: int) -> List[int]:
    return list(range(a, b + 1))


EXPLICIT_OVERRIDES: Dict[str, List[int]] = {
    "bison-bonasus": rng(1, 12),
    "lynx-lynx": rng(1, 12),
    "strix-nebulosa": rng(1, 12),
    "haliaeetus-albicilla": rng(1, 12),
    "acipenser-ruthenus": rng(1, 12),
    "ursus-arctos": rng(3, 11),
    "meles-meles": rng(3, 11),
    "spermophilus-suslicus": rng(4, 9),
    "ciconia-nigra": rng(4, 9),
    "acrocephalus-paludicola": rng(5, 8),
    "emys-orbicularis": rng(4, 9),
    "coronella-austriaca": rng(4, 9),
    "epidalea-calamita": rng(4, 10),
    "lucanus-cervus": rng(5, 8),
    "cypripedium-calceolus": rng(5, 7),
    "allium-ursinum": rng(4, 6),
    "pulsatilla-patens": rng(3, 5),
    "sarcosoma-globosum": rng(3, 5),
    "sparassis-crispa": rng(8, 10),
}

MAMMAL_HIBERNATORS_LONG = {
    "glis", "muscardinus", "dryomys", "eliomys", "spermophilus", "cricetus",
    "sicista", "erinaceus", "myotis", "nyctalus", "barbastella", "plecotus",
    "eptesicus", "pipistrellus", "vespertilio", "rhinolophus",
}

BIRD_RESIDENTS = {
    "tetrao", "lyrurus", "lagopus", "bonasa", "tetrastes", "perdix",
    "haliaeetus", "bubo", "strix", "glaucidium", "aegolius", "asio",
    "dendrocopos", "dendrocoptes", "leiopicus", "picoides", "dryocopus",
    "picus", "accipiter", "cinclus", "poecile", "parus", "lophophanes",
    "periparus", "sitta", "certhia", "regulus", "panurus", "loxia",
    "pinicola", "nucifraga", "garrulus", "corvus", "mergus", "mergellus",
    "bucephala", "cygnus",
}

BIRD_LONG_MIGRANTS = {
    "ciconia", "acrocephalus", "circaetus", "pandion", "coracias", "merops",
    "upupa", "crex", "porzana", "caprimulgus", "oriolus", "lanius",
    "clanga", "aquila", "hieraaetus", "pernis", "circus", "falco",
    "glareola", "gallinago", "limosa", "numenius", "tringa", "calidris",
    "philomachus", "charadrius", "pluvialis", "sterna", "chlidonias",
    "hydroprogne", "otus", "jynx", "anthus", "emberiza", "luscinia",
    "locustella", "ficedula", "sylvia", "curruca", "phylloscopus", "hippolais",
}

INSECT_EARLY = {"nymphalis", "gonepteryx", "bombus", "xylocopa"}

INVERT_AQUATIC = {
    "unio", "margaritifera", "anodonta", "pseudanodonta", "astacus",
    "pallaseopsis", "pallascopsis", "limnocalanus", "hirudo", "spongilla",
    "lymnaea", "viviparus", "theodoxus",
}

PLANT_FIRST_3_5 = {"pulsatilla", "hepatica", "daphne", "galanthus"}
PLANT_FIRST_4_6 = {
    "anemone", "anemonoides", "primula", "corydalis", "gagea", "scilla",
    "adonis", "isopyrum", "adoxa", "chrysosplenium", "petasites", "tussilago",
    "ficaria", "erythronium", "dentaria", "cardamine", "lathyrus", "viola",
    "allium",
}
PLANT_EVERGREENS = {
    "lycopodium", "huperzia", "diphasiastrum", "lycopodiella", "selaginella",
    "taxus", "juniperus", "ilex", "linnaea", "pyrola", "chimaphila",
    "moneses", "orthilia", "ledum", "rhododendron", "arctostaphylos",
    "empetrum", "andromeda", "chamaedaphne", "goodyera", "polystichum",
    "asplenium", "polypodium",
}
PLANT_ORCHIDS = {
    "cypripedium", "orchis", "dactylorhiza", "epipactis", "cephalanthe",
    "cephalanthera", "neottia", "listera", "ophrys", "gymnadenia",
    "platanthera", "liparis", "malaxis", "hammarbya", "corallorhiza",
    "epipogium", "herminium", "coeloglossum", "traunsteinera", "anacamptis",
    "neotinea",
}
PLANT_AQUATIC = {
    "nymphaea", "nuphar", "trapa", "aldrovanda", "isoetes", "lobelia",
    "littorella", "najas", "potamogeton", "utricularia", "salvinia",
}

MUSHROOM_SPRING = {"sarcosoma", "morchella", "gyromitra", "verpa", "sarcoscypha", "disciotis"}
MUSHROOM_PERENNIAL = {
    "fomitopsis", "ganoderma", "fomes", "phellinus", "inonotus",
    "laricifomes", "haploporus", "pycnoporellus", "rigidoporus",
    "phaeolus", "fistulina",
}


def extract_genus(name_lat: str) -> str:
    m = re.match(r"^\s*([A-Za-z-]+)", name_lat or "")
    return m.group(1).lower() if m else ""


def compute_phenology(sp_id: str, taxon_group: str, name_lat: str, biotope: str) -> List[int]:
    if sp_id in EXPLICIT_OVERRIDES:
        return list(EXPLICIT_OVERRIDES[sp_id])

    genus = extract_genus(name_lat)
    tg = (taxon_group or "").strip().lower()
    bio = (biotope or "").strip().lower()

    if tg == "mammals":
        if genus in {"ursus", "meles"}:
            return rng(3, 11)
        if genus in MAMMAL_HIBERNATORS_LONG:
            return rng(4, 10)
        return rng(1, 12)

    if tg == "birds":
        if genus in BIRD_RESIDENTS:
            return rng(1, 12)
        if genus in BIRD_LONG_MIGRANTS:
            return rng(4, 9)
        return rng(3, 10)

    if tg == "reptiles":
        return rng(4, 9)
    if tg == "amphibians":
        return rng(4, 10)
    if tg == "fish":
        return rng(1, 12)

    if tg == "insects":
        return rng(4, 9) if genus in INSECT_EARLY else rng(5, 8)

    if tg == "invertebrates":
        if bio == "aquatic" or genus in INVERT_AQUATIC:
            return rng(1, 12)
        return rng(4, 10)

    if tg == "vascular_plants":
        if genus in PLANT_FIRST_3_5:
            return rng(3, 5)
        if genus in PLANT_FIRST_4_6:
            return rng(4, 6)
        if genus in PLANT_EVERGREENS:
            return rng(1, 12)
        if genus in PLANT_ORCHIDS:
            return rng(5, 8)
        if bio == "aquatic" or genus in PLANT_AQUATIC:
            return rng(6, 9)
        return rng(5, 9)

    if tg == "algae":
        return rng(4, 10)
    if tg in ("mosses", "lichens"):
        return rng(1, 12)

    if tg == "mushrooms":
        if genus in MUSHROOM_SPRING:
            return rng(3, 5)
        if genus in MUSHROOM_PERENNIAL:
            return rng(1, 12)
        return rng(7, 10)

    return rng(5, 9)


def calibrate():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT id, taxon_group, name_lat, biotope FROM species"
    ).fetchall()

    calibrated: Dict[str, List[int]] = {}
    month_counts: Counter = Counter()

    for r in rows:
        months = sorted({m for m in compute_phenology(r["id"], r["taxon_group"], r["name_lat"], r["biotope"]) if 1 <= m <= 12})
        if not months:
            months = rng(5, 9)
        calibrated[r["id"]] = months
        for m in months:
            month_counts[m] += 1
        conn.execute(
            "UPDATE species SET phenology_months = ? WHERE id = ?",
            (json.dumps(months), r["id"]),
        )
    conn.commit()
    conn.close()

    if os.path.exists(JSON_PATH):
        with open(JSON_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        for item in data:
            sp_id = item.get("id")
            if sp_id in calibrated:
                item["phenology_months"] = calibrated[sp_id]
        with open(JSON_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"Calibrated {len(calibrated)} species.")
    print("Species per month (1..12):", {m: month_counts.get(m, 0) for m in range(1, 13)})


if __name__ == "__main__":
    calibrate()
