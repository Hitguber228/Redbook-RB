import pytest
import os
import tempfile
import gc
from src.database.db import DatabaseManager

@pytest.fixture
def test_db():
    # Создаем временную тестовую базу данных
    fd, temp_db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    db = DatabaseManager(db_path=temp_db_path)
    yield db
    del db
    gc.collect()
    try:
        if os.path.exists(temp_db_path):
            os.remove(temp_db_path)
    except Exception:
        pass

def test_database_initialization(test_db):
    species = test_db.get_species()
    assert len(species) >= 19, "В базе должно быть не менее 19 верифицированных видов"

def test_species_nomenclature(test_db):
    bison = test_db.get_species_by_id("bison-bonasus")
    assert bison is not None
    assert bison["name_ru"] == "Европейский зубр"
    assert bison["name_be"] == "Еўрапейскі зубр"
    assert bison["name_lat"] == "Bison bonasus"
    assert bison["category"] in ["II", "IV"]
    assert bison["kingdom"] == "animals"
    assert os.path.exists(os.path.join("assets", bison["image_url"].lstrip("/")))

def test_filter_by_category(test_db):
    cat_1_species = test_db.get_species(category="I")
    assert len(cat_1_species) > 0
    for s in cat_1_species:
        assert s["category"] == "I"

def test_filter_by_kingdom(test_db):
    plants = test_db.get_species(kingdom="plants")
    assert len(plants) > 0
    for p in plants:
        assert p["kingdom"] == "plants"

    fungi = test_db.get_species(kingdom="fungi")
    assert len(fungi) >= 2
    for f in fungi:
        assert f["kingdom"] == "fungi"

def test_filter_by_region(test_db):
    brest_species = test_db.get_species(region="Брестская")
    assert len(brest_species) >= 10
    vitebsk_species = test_db.get_species(region="Витебская")
    assert len(vitebsk_species) >= 8

def test_search_species(test_db):
    # Поиск по-русски
    results_ru = test_db.get_species(query="рысь")
    assert any(s["id"] == "lynx-lynx" for s in results_ru)

    # Поиск по латыни
    results_lat = test_db.get_species(query="Ciconia")
    assert any(s["id"] == "ciconia-nigra" for s in results_lat)

    # Поиск на белорусском языке
    results_be = test_db.get_species(query="бусел")
    assert any(s["id"] == "ciconia-nigra" for s in results_be)

def test_biotope_and_sorting(test_db):
    forests = test_db.get_species(biotope="forest")
    assert len(forests) > 100
    for s in forests:
        assert s["biotope"] == "forest"

    wetlands = test_db.get_species(biotope="wetland")
    assert len(wetlands) > 20

    # Sorting
    asc_species = test_db.get_species(sort_by="name_asc")
    assert asc_species[0]["name_ru"] <= asc_species[1]["name_ru"]

    desc_species = test_db.get_species(sort_by="name_desc")
    assert desc_species[0]["name_ru"] >= desc_species[1]["name_ru"]

    cat_asc = test_db.get_species(sort_by="category_asc")
    assert cat_asc[0]["category"] == "I"

    regions_desc = test_db.get_species(sort_by="regions_desc")
    assert len(regions_desc[0]["distribution_rb"]) >= len(regions_desc[-1]["distribution_rb"])

def test_filter_by_national_park(test_db):
    bp_species = test_db.get_species(national_park="Беловежская пуща")
    assert len(bp_species) > 5
    for s in bp_species:
        assert any("Беловежская" in p for p in s["national_parks"])

def test_observations_diary(test_db):
    initial_count = len(test_db.get_observations())
    obs_id = test_db.add_observation(
        species_guess="Рысь европейская",
        user_name="Студент-биолог",
        notes="Замечены характерные круглые следы на снегу в Налибокской пуще",
        lat=53.9500,
        lng=26.4200,
        date_str="2026-11-07 14:00",
        photo_path="/tmp/lynx_track.jpg",
        species_id="lynx-lynx",
    )
    assert obs_id > 0
    updated_obs = test_db.get_observations()
    assert len(updated_obs) == initial_count + 1
    assert updated_obs[0]["user_name"] == "Студент-биолог"
    assert updated_obs[0]["photo_path"] == "/tmp/lynx_track.jpg"

    # Проверка удаления записи
    assert test_db.delete_observation(obs_id) is True
    assert test_db.delete_observation(obs_id) is False
    assert len(test_db.get_observations()) == initial_count


def test_belarusian_localization_data(test_db):
    from src.database.species_be_data import (
        SPECIES_BE_TRANSLATIONS,
        REGION_TRANSLATIONS_BE,
        PARK_TRANSLATIONS_BE,
        TAXON_TRANSLATIONS,
    )
    # Проверка наполненности реестра
    all_species = test_db.get_species()
    assert len(all_species) >= 500, "В обновленном реестре должно быть более 500 видов"
    for sp in all_species:
        assert sp["name_be"] and len(sp["name_be"]) > 1, f"Вид {sp['id']} не имеет белорусского названия"
        assert sp["name_ru"] and len(sp["name_ru"]) > 1
        assert sp["category"] in ["I", "II", "III", "IV"]

    # Проверка областей
    for reg in ["Брестская", "Витебская", "Гомельская", "Гродненская", "Минская", "Могилевская"]:
        assert reg in REGION_TRANSLATIONS_BE
        assert len(REGION_TRANSLATIONS_BE[reg]) > 3

    # Проверка таксонов
    for tax in ["animals", "plants", "fungi", "mammals", "birds"]:
        assert tax in TAXON_TRANSLATIONS
        assert "be" in TAXON_TRANSLATIONS[tax]

def test_filter_by_region_be_and_no_audio(test_db):
    # Голоса / аудиозаписи полностью отключены
    assert test_db.get_species(has_sound_only=True) == []

    # Фильтрация по белорусскому наименованию области
    minsk_be = test_db.get_species(region="Мінская")
    minsk_ru = test_db.get_species(region="Минская")
    assert len(minsk_be) == len(minsk_ru)
    assert len(minsk_be) > 0


def test_catalog_counts_and_bookmarks(test_db):
    counts = test_db.get_catalog_counts()
    assert counts["total"] >= 515
    assert sum(counts["kingdom"].values()) == counts["total"]
    assert sum(counts["category"].values()) == counts["total"]

    assert test_db.is_bookmarked("bison-bonasus") is False
    assert test_db.toggle_bookmark("bison-bonasus") is True
    assert "bison-bonasus" in test_db.get_bookmarked_ids()
    assert test_db.toggle_bookmark("bison-bonasus") is False


def test_map_data_js_synced_with_sqlite():
    import json
    from src.database.db import db_manager

    with open("assets/map/map_data.js", "r", encoding="utf-8") as f:
        raw = f.read()
    start = raw.index("[")
    end = raw.rindex("]") + 1
    map_items = json.loads(raw[start:end])

    db_ids = {s["id"] for s in db_manager.get_species()}
    map_ids = {item["id"] for item in map_items}
    assert len(map_items) == len(db_ids)
    assert map_ids == db_ids


def test_no_audio_urls_in_database():
    from src.database.db import db_manager

    assert db_manager.get_species(has_sound_only=True) == []
    assert not any(sp.get("sound_url") or sp.get("sound_title") for sp in db_manager.get_species())


def test_no_placeholder_stubs_in_species_descriptions():
    from src.database.db import db_manager

    for sp in db_manager.get_species():
        assert not sp["description_ru"].startswith("Редкий вид флоры и фауны Беларуси")
        assert not sp["morphology"].startswith("Характерные морфологические и биологические признаки вида")
        assert not (sp.get("look_alike_species") or "").startswith("Сходные широко распространенные виды")


def test_phenology_calibrated():
    from collections import Counter
    from src.database.db import db_manager

    all_sp = db_manager.get_species()
    assert len(all_sp) == 515
    month_counts = Counter()
    by_id = {}
    for sp in all_sp:
        months = sp["phenology_months"]
        assert isinstance(months, list) and len(months) > 0
        assert months == sorted(set(months))
        assert all(isinstance(m, int) and 1 <= m <= 12 for m in months)
        for m in months:
            month_counts[m] += 1
        by_id[sp["id"]] = sp

    assert month_counts[1] >= 80
    assert month_counts[12] >= 80
    for m in range(1, 13):
        assert month_counts[m] >= 60

    assert by_id["bison-bonasus"]["phenology_months"] == list(range(1, 13))
    assert 1 not in by_id["ursus-arctos"]["phenology_months"]
    assert 12 not in by_id["ursus-arctos"]["phenology_months"]
    assert 1 not in by_id["ciconia-nigra"]["phenology_months"]


def test_cyrillic_case_insensitive_and_belarusian_i_search(test_db):
    """Проверяет поиск с заглавными кириллическими буквами, 'ё'/'е' и белорусской 'і'."""
    bear_lower = test_db.get_species(query="бурый")
    bear_upper = test_db.get_species(query="БУРЫЙ")
    assert any(s["id"] == "ursus-arctos" for s in bear_lower)
    assert len(bear_lower) == len(bear_upper)

    stork_yo = test_db.get_species(query="чёрный аист")
    stork_ye = test_db.get_species(query="черный аист")
    assert any(s["id"] == "ciconia-nigra" for s in stork_yo)
    assert [s["id"] for s in stork_yo] == [s["id"] for s in stork_ye]

    # В белорусских названиях не должно остаться латинской ASCII 'i' внутри кириллических слов
    import re
    latin_in_cyr_re = re.compile(r"[\u0400-\u04ff][iI]|[iI][\u0400-\u04ff]")
    for sp in test_db.get_species():
        assert not latin_in_cyr_re.search(sp["name_be"]), f"Mixed Latin 'i' in name_be of {sp['id']}: {sp['name_be']}"

    # Поиск с белорусской 'і' и латинской 'i' даёт идентичный результат
    be_cyr_i = test_db.get_species(query="сініца")
    be_lat_i = test_db.get_species(query="сiнiца")
    assert [s["id"] for s in be_cyr_i] == [s["id"] for s in be_lat_i]


def test_db_migration_survives_schema_column_addition(tmp_path):
    """Проверяет, что миграция БД по пересечению колонок не теряет дневник при изменении схемы."""
    from contextlib import closing
    import shutil
    import sqlite3
    from src.utils import resolve_writable_db_path

    bundled = tmp_path / "bundle_v1.db"
    shutil.copy2("redbook.db", bundled)
    target_dir = tmp_path / "app_storage"

    writable = resolve_writable_db_path(str(bundled), str(target_dir))
    with closing(sqlite3.connect(writable)) as conn:
        conn.execute(
            "INSERT INTO observations (species_id, species_guess, user_name, notes, latitude, longitude, date_created) "
            "VALUES ('lynx-lynx', 'Рысь', 'Биолог Анна', 'След на снегу', 54.7, 28.3, '2026-12-14 09:30')"
        )
        conn.execute("INSERT OR IGNORE INTO bookmarks (species_id) VALUES ('lynx-lynx')")
        conn.commit()

    # Имитируем новую версию APK, где в таблицу observations добавлена новая колонка
    with closing(sqlite3.connect(bundled)) as conn:
        conn.execute("ALTER TABLE observations ADD COLUMN altitude_m REAL DEFAULT 0.0")
        conn.commit()

    writable_after = resolve_writable_db_path(str(bundled), str(target_dir))
    assert writable_after == writable
    with closing(sqlite3.connect(writable_after)) as conn:
        rows = conn.execute("SELECT user_name, species_id FROM observations WHERE user_name = 'Биолог Анна'").fetchall()
        bms = conn.execute("SELECT species_id FROM bookmarks WHERE species_id = 'lynx-lynx'").fetchall()
    assert len(rows) == 1 and rows[0][1] == "lynx-lynx"
    assert len(bms) == 1




