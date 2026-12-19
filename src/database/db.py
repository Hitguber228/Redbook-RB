"""
Менеджер SQLite-базы данных и потокобезопасный in-memory кэш реестра 515 видов
Красной книги Республики Беларусь.
"""

from contextlib import contextmanager
import json
import sqlite3
import threading
from typing import Any, Dict, Iterator, List, Optional, Tuple

from ..domain_constants import (
    REGION_SEARCH_ROOTS,
    canonicalize_region,
    normalize_search_text,
)
from ..utils import resolve_writable_db_path
from .seed_data import load_initial_quizzes_data, load_initial_species_data

DB_PATH = resolve_writable_db_path()

SpeciesCacheEntry = Tuple[Dict[str, Any], str, str, str]


class DatabaseManager:
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self._cache_lock = threading.Lock()
        self._configured_db_path: Optional[str] = None
        self._cached_db_path: Optional[str] = None
        self._species_entries: Optional[List[SpeciesCacheEntry]] = None
        self._species_by_id: Optional[Dict[str, Dict[str, Any]]] = None
        self._catalog_counts: Optional[Dict[str, Any]] = None
        self._init_and_seed()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        if self._configured_db_path != self.db_path:
            try:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.execute("PRAGMA synchronous=NORMAL")
                conn.execute("PRAGMA busy_timeout=5000")
            except sqlite3.Error:
                pass
            self._configured_db_path = self.db_path
        return conn

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        conn = self._get_connection()
        try:
            yield conn
        finally:
            conn.close()

    def invalidate_cache(self) -> None:
        """Сбрасывает in-memory кэш справочника видов (например, при смене db_path в тестах)."""
        with self._cache_lock:
            self._cached_db_path = None
            self._species_entries = None
            self._species_by_id = None
            self._catalog_counts = None

    def _init_and_seed(self) -> None:
        with self._connection() as conn:
            cursor = conn.cursor()
            existing_tables = {
                str(r[0])
                for r in cursor.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            }
            required_tables = {"species", "quizzes", "observations", "bookmarks"}
            schema_changed = False

            if not required_tables.issubset(existing_tables):
                cursor.execute("""
                CREATE TABLE IF NOT EXISTS species (
                    id TEXT PRIMARY KEY,
                    name_ru TEXT NOT NULL,
                    name_be TEXT NOT NULL,
                    name_lat TEXT NOT NULL,
                    kingdom TEXT NOT NULL,
                    taxon_group TEXT NOT NULL,
                    category TEXT NOT NULL,
                    description_ru TEXT NOT NULL,
                    description_be TEXT NOT NULL,
                    morphology TEXT NOT NULL,
                    look_alike_species TEXT,
                    habitat TEXT NOT NULL,
                    distribution_rb TEXT NOT NULL,
                    national_parks TEXT NOT NULL,
                    limiting_factors TEXT NOT NULL,
                    protection_measures TEXT NOT NULL,
                    phenology_months TEXT NOT NULL,
                    image_url TEXT NOT NULL,
                    sound_url TEXT,
                    sound_title TEXT,
                    coordinates_json TEXT,
                    is_featured INTEGER DEFAULT 0,
                    biotope TEXT DEFAULT 'forest'
                )
                """)

                cursor.execute("""
                CREATE TABLE IF NOT EXISTS quizzes (
                    id INTEGER PRIMARY KEY,
                    quiz_type TEXT NOT NULL,
                    question_ru TEXT NOT NULL,
                    question_be TEXT NOT NULL,
                    options_ru TEXT NOT NULL,
                    options_be TEXT NOT NULL,
                    correct_index INTEGER NOT NULL,
                    explanation_ru TEXT NOT NULL,
                    explanation_be TEXT NOT NULL,
                    media_url TEXT,
                    related_species_id TEXT
                )
                """)

                cursor.execute("""
                CREATE TABLE IF NOT EXISTS observations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    species_id TEXT,
                    species_guess TEXT NOT NULL,
                    user_name TEXT NOT NULL,
                    notes TEXT NOT NULL,
                    latitude REAL NOT NULL,
                    longitude REAL NOT NULL,
                    date_created TEXT NOT NULL,
                    photo_path TEXT
                )
                """)

                cursor.execute("""
                CREATE TABLE IF NOT EXISTS bookmarks (
                    species_id TEXT PRIMARY KEY
                )
                """)
                schema_changed = True

            existing_indexes = {
                str(r[0])
                for r in cursor.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()
            }
            if "idx_quizzes_type" not in existing_indexes or "idx_observations_species" not in existing_indexes:
                cursor.execute("CREATE INDEX IF NOT EXISTS idx_quizzes_type ON quizzes(quiz_type)")
                cursor.execute("CREATE INDEX IF NOT EXISTS idx_observations_species ON observations(species_id)")
                schema_changed = True

            species_count = int(cursor.execute("SELECT COUNT(*) FROM species").fetchone()[0])
            if species_count < 515:
                seed_species = load_initial_species_data()
                if species_count < len(seed_species):
                    for s in seed_species:
                        cursor.execute(
                            """
                            INSERT OR REPLACE INTO species (
                                id, name_ru, name_be, name_lat, kingdom, taxon_group, category,
                                description_ru, description_be, morphology, look_alike_species,
                                habitat, distribution_rb, national_parks, limiting_factors,
                                protection_measures, phenology_months, image_url, sound_url,
                                sound_title, coordinates_json, is_featured, biotope
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                s["id"],
                                s["name_ru"],
                                s["name_be"],
                                s["name_lat"],
                                s["kingdom"],
                                s["taxon_group"],
                                s["category"],
                                s["description_ru"],
                                s["description_be"],
                                s["morphology"],
                                s.get("look_alike_species"),
                                s["habitat"],
                                json.dumps(s["distribution_rb"], ensure_ascii=False),
                                json.dumps(s["national_parks"], ensure_ascii=False),
                                s["limiting_factors"],
                                s["protection_measures"],
                                json.dumps(s["phenology_months"]),
                                s["image_url"],
                                s.get("sound_url"),
                                s.get("sound_title"),
                                json.dumps(s.get("coordinates", [])),
                                1 if s.get("is_featured") else 0,
                                s.get("biotope", "forest"),
                            ),
                        )
                    schema_changed = True

            quizzes_count = int(cursor.execute("SELECT COUNT(*) FROM quizzes").fetchone()[0])
            if quizzes_count < 50:
                seed_quizzes = load_initial_quizzes_data()
                if quizzes_count < len(seed_quizzes):
                    for q in seed_quizzes:
                        cursor.execute(
                            """
                            INSERT OR REPLACE INTO quizzes (
                                id, quiz_type, question_ru, question_be, options_ru, options_be,
                                correct_index, explanation_ru, explanation_be, media_url, related_species_id
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                q["id"],
                                q["quiz_type"],
                                q["question_ru"],
                                q["question_be"],
                                json.dumps(q["options_ru"], ensure_ascii=False),
                                json.dumps(q["options_be"], ensure_ascii=False),
                                q["correct_index"],
                                q["explanation_ru"],
                                q["explanation_be"],
                                q.get("media_url"),
                                q.get("related_species_id"),
                            ),
                        )
                    schema_changed = True

            if schema_changed:
                conn.commit()

    def _ensure_species_cache(self) -> Tuple[List[SpeciesCacheEntry], Dict[str, Dict[str, Any]], Dict[str, Any]]:
        with self._cache_lock:
            if (
                self._species_entries is not None
                and self._species_by_id is not None
                and self._catalog_counts is not None
                and self._cached_db_path == self.db_path
            ):
                return self._species_entries, self._species_by_id, self._catalog_counts

            with self._connection() as conn:
                rows = conn.execute("SELECT * FROM species").fetchall()

            entries: List[SpeciesCacheEntry] = []
            by_id: Dict[str, Dict[str, Any]] = {}
            kingdom_counts: Dict[str, int] = {}
            category_counts: Dict[str, int] = {}
            taxon_counts: Dict[str, int] = {}
            biotope_counts: Dict[str, int] = {}

            for row in rows:
                item = dict(row)
                dist = json.loads(item["distribution_rb"] or "[]")
                parks = json.loads(item["national_parks"] or "[]")
                months = json.loads(item["phenology_months"] or "[]")
                coords = json.loads(item["coordinates_json"] or "[]")

                item["distribution_rb"] = dist
                item["national_parks"] = parks
                item["phenology_months"] = months
                item["coordinates"] = coords
                item["is_featured"] = bool(item["is_featured"])

                search_blob = normalize_search_text(
                    f"{item.get('name_ru', '')} {item.get('name_be', '')} "
                    f"{item.get('name_lat', '')} {item.get('habitat', '')}"
                )
                dist_norm = normalize_search_text(" | ".join(str(x) for x in dist))
                parks_norm = normalize_search_text(" | ".join(str(x) for x in parks))

                entries.append((item, search_blob, dist_norm, parks_norm))
                by_id[item["id"]] = item

                k_val = item.get("kingdom")
                if k_val is not None:
                    kingdom_counts[str(k_val)] = kingdom_counts.get(str(k_val), 0) + 1
                c_val = item.get("category")
                if c_val is not None:
                    category_counts[str(c_val)] = category_counts.get(str(c_val), 0) + 1
                t_val = item.get("taxon_group")
                if t_val is not None:
                    taxon_counts[str(t_val)] = taxon_counts.get(str(t_val), 0) + 1
                b_val = item.get("biotope")
                if b_val is not None:
                    biotope_counts[str(b_val)] = biotope_counts.get(str(b_val), 0) + 1

            counts = {
                "total": len(entries),
                "kingdom": kingdom_counts,
                "category": category_counts,
                "taxon_group": taxon_counts,
                "biotope": biotope_counts,
            }
            self._species_entries = entries
            self._species_by_id = by_id
            self._catalog_counts = counts
            self._cached_db_path = self.db_path
            return entries, by_id, counts

    def get_species(
        self,
        query: Optional[str] = None,
        category: Optional[str] = None,
        kingdom: Optional[str] = None,
        region: Optional[str] = None,
        taxon_group: Optional[str] = None,
        national_park: Optional[str] = None,
        biotope: Optional[str] = None,
        sort_by: str = "name_asc",
        language: str = "ru",
        has_sound_only: bool = False,
        featured_only: bool = False,
    ) -> List[Dict[str, Any]]:
        entries, _, _ = self._ensure_species_cache()

        q_norm = normalize_search_text(query) if query and query.strip() else ""
        np_norm = normalize_search_text(national_park) if national_park and national_park.strip() else ""
        reg_root = ""
        if region and region.strip():
            reg_clean = (
                region.replace(" вобласць", "")
                .replace(" область", "")
                .replace(" вобл.", "")
                .replace(" обл.", "")
                .strip()
            )
            canon = canonicalize_region(reg_clean)
            reg_root = REGION_SEARCH_ROOTS.get(canon or "", normalize_search_text(reg_clean)[:4])

        matched: List[Dict[str, Any]] = []
        for item, search_blob, dist_norm, parks_norm in entries:
            if featured_only and not item["is_featured"]:
                continue
            if has_sound_only and not item.get("sound_url"):
                continue
            if category and item.get("category") != category:
                continue
            if kingdom and item.get("kingdom") != kingdom:
                continue
            if taxon_group and item.get("taxon_group") != taxon_group:
                continue
            if biotope and item.get("biotope") != biotope:
                continue
            if np_norm and np_norm not in parks_norm:
                continue
            if reg_root and reg_root not in dist_norm:
                continue
            if q_norm and q_norm not in search_blob:
                continue
            matched.append(dict(item))

        name_col = "name_be" if language == "be" else "name_ru"
        if sort_by == "name_asc":
            matched.sort(key=lambda s: s.get(name_col) or "")
        elif sort_by == "name_desc":
            matched.sort(key=lambda s: s.get(name_col) or "", reverse=True)
        elif sort_by == "category_asc":
            matched.sort(key=lambda s: (s.get("category") or "", s.get(name_col) or ""))
        elif sort_by == "category_desc":
            matched.sort(key=lambda s: s.get(name_col) or "")
            matched.sort(key=lambda s: s.get("category") or "", reverse=True)
        elif sort_by == "regions_desc":
            matched.sort(key=lambda s: len(s.get("distribution_rb", [])), reverse=True)

        return matched

    def get_catalog_counts(self) -> Dict[str, Any]:
        """Возвращает закэшированные счётчики видов по царствам, категориям, таксонам и биотопам."""
        _, _, counts = self._ensure_species_cache()
        return {
            "total": counts["total"],
            "kingdom": dict(counts["kingdom"]),
            "category": dict(counts["category"]),
            "taxon_group": dict(counts["taxon_group"]),
            "biotope": dict(counts["biotope"]),
        }

    def get_bookmarked_ids(self) -> List[str]:
        with self._connection() as conn:
            rows = conn.execute("SELECT species_id FROM bookmarks").fetchall()
            return [str(r[0]) for r in rows]

    def is_bookmarked(self, species_id: str) -> bool:
        with self._connection() as conn:
            row = conn.execute("SELECT 1 FROM bookmarks WHERE species_id = ?", (species_id,)).fetchone()
            return row is not None

    def toggle_bookmark(self, species_id: str) -> bool:
        """Добавляет или удаляет вид из избранного. Возвращает новое состояние (True = в избранном)."""
        with self._connection() as conn:
            cursor = conn.cursor()
            exists = cursor.execute("SELECT 1 FROM bookmarks WHERE species_id = ?", (species_id,)).fetchone() is not None
            if exists:
                cursor.execute("DELETE FROM bookmarks WHERE species_id = ?", (species_id,))
                conn.commit()
                return False
            cursor.execute("INSERT OR IGNORE INTO bookmarks (species_id) VALUES (?)", (species_id,))
            conn.commit()
            return True

    def get_species_by_id(self, species_id: str) -> Optional[Dict[str, Any]]:
        if not species_id:
            return None
        _, by_id, _ = self._ensure_species_cache()
        found = by_id.get(species_id)
        return dict(found) if found is not None else None

    def get_quizzes(self, quiz_type: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._connection() as conn:
            if quiz_type:
                rows = conn.execute("SELECT * FROM quizzes WHERE quiz_type = ?", (quiz_type,)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM quizzes").fetchall()
            result: List[Dict[str, Any]] = []
            for row in rows:
                item = dict(row)
                item["options_ru"] = json.loads(item["options_ru"])
                item["options_be"] = json.loads(item["options_be"])
                result.append(item)
            return result

    def add_observation(
        self,
        species_guess: str,
        user_name: str,
        notes: str,
        lat: float,
        lng: float,
        date_str: str,
        photo_path: Optional[str] = None,
        species_id: Optional[str] = None,
    ) -> int:
        with self._connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO observations (species_id, species_guess, user_name, notes, latitude, longitude, date_created, photo_path)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (species_id, species_guess, user_name, notes, lat, lng, date_str, photo_path),
            )
            conn.commit()
            return int(cursor.lastrowid)

    def get_observations(self) -> List[Dict[str, Any]]:
        with self._connection() as conn:
            rows = conn.execute("SELECT * FROM observations ORDER BY id DESC").fetchall()
            return [dict(r) for r in rows]

    def delete_observation(self, obs_id: int) -> bool:
        with self._connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM observations WHERE id = ?", (obs_id,))
            conn.commit()
            return cursor.rowcount > 0


db_manager = DatabaseManager()
