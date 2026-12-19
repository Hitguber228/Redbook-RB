"""
Быстро (в 10 потоков) загружает реальные полевые фотографии (quality_grade=research)
из открытого API iNaturalist для:
1. 15 обычных видов Беларуси (assets/ai/common_species/<id>/) — чтобы ИИ не путал их с редкими.
2. Топ-25 знаковых видов Красной книги РБ (assets/ai/field_photos/<id>/) — разные ракурсы в природе.
После загрузки автоматически пересобирает assets/ai/species_index.npz.
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
import sqlite3
import urllib.parse
import urllib.request
from typing import List, Tuple

from build_field_index import build_index

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DB_PATH = os.path.join(ROOT_DIR, "redbook.db")
AI_DIR = os.path.join(ROOT_DIR, "assets", "ai")
FIELD_PHOTOS_DIR = os.path.join(AI_DIR, "field_photos")
COMMON_DIR = os.path.join(AI_DIR, "common_species")
USER_AGENT = "RedBookBelarusBot/1.0 (educational biodiversity app)"


def _fetch_inat_urls(taxon_name: str, limit: int = 4) -> List[str]:
    q = urllib.parse.quote(taxon_name)
    url = (
        f"https://api.inaturalist.org/v1/observations?"
        f"taxon_name={q}&per_page={limit * 2}&photos=true&quality_grade=research&order=desc&order_by=votes"
    )
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return []

    urls: List[str] = []
    for obs in data.get("results", []):
        photos = obs.get("photos") or []
        if not photos:
            continue
        raw_url = photos[0].get("url", "")
        if not raw_url:
            continue
        med_url = raw_url.replace("square.", "medium.")
        if med_url not in urls:
            urls.append(med_url)
        if len(urls) >= limit:
            break
    return urls


def _download_file(url: str, dest_path: str) -> bool:
    if os.path.exists(dest_path) and os.path.getsize(dest_path) > 1000:
        return True
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=7) as resp:
            raw = resp.read()
        if len(raw) < 1000:
            return False
        os.makedirs(os.path.dirname(dest_path), exist_ok=True)
        with open(dest_path, "wb") as f:
            f.write(raw)
        return True
    except Exception:
        return False


def _fetch_and_download_species(kind: str, sp_id: str, lat_name: str, out_dir: str, per_species: int) -> Tuple[str, int]:
    urls = _fetch_inat_urls(lat_name, limit=per_species)
    ok = 0
    for idx, u in enumerate(urls, start=1):
        dest = os.path.join(out_dir, sp_id, f"{kind}_{idx}.jpg")
        if _download_file(u, dest):
            ok += 1
    return kind, ok


def main(per_species: int = 4, max_featured: int = 25) -> None:
    tasks: List[Tuple[str, str, str, str]] = []

    # 1. 15 обычных видов из catalog.json
    catalog_path = os.path.join(COMMON_DIR, "catalog.json")
    with open(catalog_path, "r", encoding="utf-8") as f:
        for item in json.load(f):
            tasks.append(("common", item["id"], item["name_lat"], COMMON_DIR))

    # 2. Топ-25 знаковых видов Красной книги РБ (is_featured = 1)
    conn = sqlite3.connect(DB_PATH)
    try:
        featured_rows = conn.execute(
            "SELECT id, name_lat FROM species WHERE is_featured = 1 ORDER BY category ASC, name_ru ASC LIMIT ?",
            (max_featured,),
        ).fetchall()
    finally:
        conn.close()

    for sp_id, lat in featured_rows:
        tasks.append(("wild", sp_id, lat, FIELD_PHOTOS_DIR))

    common_dl = 0
    field_dl = 0
    with ThreadPoolExecutor(max_workers=10) as pool:
        futures = [
            pool.submit(_fetch_and_download_species, kind, sp_id, lat, out_dir, per_species)
            for kind, sp_id, lat, out_dir in tasks
        ]
        for fut in as_completed(futures):
            kind, ok = fut.result()
            if kind == "common":
                common_dl += ok
            else:
                field_dl += ok

    print(f"Downloaded: {field_dl} Red Book field photos, {common_dl} common species photos.")
    stats = build_index()
    print("Rebuilt species_index.npz:", stats)


if __name__ == "__main__":
    main()
