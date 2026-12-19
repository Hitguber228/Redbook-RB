"""
Синхронизирует статический источник данных карты assets/map/map_data.js
напрямую с актуальной SQLite-базой redbook.db.
"""

import json
import os
import sqlite3

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DB_PATH = os.path.join(ROOT_DIR, "redbook.db")
OUT_PATH = os.path.join(ROOT_DIR, "assets", "map", "map_data.js")


def sync_map_data(db_path: str = DB_PATH, out_path: str = OUT_PATH) -> int:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT * FROM species ORDER BY name_ru ASC").fetchall()
    finally:
        conn.close()

    items = []
    for r in rows:
        coords = json.loads(r["coordinates_json"] or "[]")
        dist = json.loads(r["distribution_rb"] or "[]")
        parks = json.loads(r["national_parks"] or "[]")
        items.append({
            "id": r["id"],
            "name_ru": r["name_ru"],
            "name_be": r["name_be"],
            "name_lat": r["name_lat"],
            "category": r["category"],
            "kingdom": r["kingdom"],
            "taxon_group": r["taxon_group"],
            "image_url": r["image_url"],
            "habitat": r["habitat"],
            "distribution_rb": dist,
            "national_parks": parks,
            "description_ru": r["description_ru"],
            "description_be": r["description_be"],
            "morphology": r["morphology"],
            "look_alike_species": r["look_alike_species"],
            "sound_url": r["sound_url"],
            "sound_title": r["sound_title"],
            "coordinates": coords,
        })

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("// Данные Красной книги Беларуси для интерактивной карты (автогенерация из redbook.db)\n")
        f.write("const REDBOOK_SPECIES = ")
        json.dump(items, f, ensure_ascii=False, indent=2)
        f.write(";\n")

    return len(items)


if __name__ == "__main__":
    count = sync_map_data()
    print(f"Synced {count} species from redbook.db -> assets/map/map_data.js")
