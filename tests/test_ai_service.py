import pytest
from src.services.ai_service import ai_service

def test_identify_bison_by_morphology():
    res = ai_service.identify_species(hint="крупное рогатое животное с бородой и горбом")
    assert res["species_id"] == "bison-bonasus"
    assert res["confidence"] >= 0.7
    assert res["category"] in ["II", "IV"]

def test_identify_lynx_track():
    res = ai_service.identify_species(hint="круглый след кошачьих на снегу без когтей", is_track=True)
    assert res["species_id"] == "lynx-lynx"
    assert "рысь" in res["name_ru"].lower()


def test_identify_text_respects_taxon_filter():
    res = ai_service.identify_species(hint="лесной редкий вид Беларуси", taxon_filter="birds")
    assert res is not None
    from src.database.db import db_manager
    for cand in res["top_candidates"]:
        sp = db_manager.get_species_by_id(cand["id"])
        assert sp["taxon_group"] == "birds"

def test_identify_by_real_image():
    import os
    img_path = os.path.abspath("assets/images/species/bison-bonasus.jpg")
    res = ai_service.identify_species(image_path=img_path)
    assert res is not None
    assert "confidence" in res
    assert res["confidence"] > 0.5
    assert len(res["top_candidates"]) > 0

def test_clipboard_image_format_support():
    import os
    from PIL import Image
    from src.utils import get_temp_uploads_dir
    # Сплошная серо-синяя заливка должна корректно обрабатываться И отсекаться как OOD (не вид КК РБ)
    test_img_path = os.path.join(get_temp_uploads_dir(), "test_paste.jpg")
    img = Image.new("RGB", (100, 100), color=(73, 109, 137))
    img.save(test_img_path)
    try:
        res = ai_service.identify_species(image_path=test_img_path)
        assert res is not None
        assert "species_id" in res
        assert res["is_ood"] is True
        assert res["is_uncertain"] is True
        assert res["confidence"] < 0.46
    finally:
        if os.path.exists(test_img_path):
            os.remove(test_img_path)

def test_identify_by_image_with_hybrid_hint():
    import os
    img_path = os.path.abspath("assets/images/species/bison-bonasus.jpg")
    res = ai_service.identify_species(image_path=img_path, hint="зубр")
    assert res is not None
    assert res["species_id"] == "bison-bonasus"
    assert res["confidence"] >= 0.85

def test_identify_by_image_with_taxon_filter():
    import os
    img_path = os.path.abspath("assets/images/species/bison-bonasus.jpg")
    res = ai_service.identify_species(image_path=img_path, taxon_filter="mammals")
    assert res is not None
    assert res["species_id"] == "bison-bonasus"
    # Verify candidates are mammals
    from src.database.db import db_manager
    for cand in res["top_candidates"]:
        sp = db_manager.get_species_by_id(cand["id"])
        assert sp["taxon_group"] == "mammals"


def test_ai_service_belarusian_localization():
    import os
    img_path = os.path.abspath("assets/images/species/bison-bonasus.jpg")
    res_img = ai_service.identify_species(image_path=img_path, hint="зубр", language="be")
    assert "Еўрапейскі" in res_img["name_be"]
    assert "катэгорыя" in res_img["warning"].lower() or "ахоўны" in res_img["warning"].lower()
    assert "Імавернасць" in res_img["distinguishing_features"] or "Лакальны ШІ" in res_img["distinguishing_features"]

    res_txt = ai_service.identify_species(hint="круглый след кошачьих без когтей", is_track=True, language="be")
    assert res_txt["species_id"] == "lynx-lynx"
    assert "Еўрапейскую рысь" in (res_txt["track_comment"] or "")


def test_ai_common_species_and_context_boost():
    # Обычный не-краснокнижный вид должен честно распознаваться как common_species
    res_ru = ai_service.identify_species(hint="белый аист", language="ru")
    assert res_ru["is_common"] is True
    assert res_ru["status"] == "common_species"
    assert "Белый аист" in res_ru["status_title"]

    res_be = ai_service.identify_species(hint="белы бусел", language="be")
    assert res_be["is_common"] is True
    assert "Белы бусел" in res_be["status_title"]

    # Контекстный скоринг по региону и сезону
    from src.database.db import db_manager
    bison = db_manager.get_species_by_id("bison-bonasus")
    boost_match = ai_service._compute_context_boost(bison, region="Брестская", month=bison["phenology_months"][0])
    assert boost_match > 0.0

    # Проверка пересборки мультипрототипного индекса с полевым и обычным фото
    import os
    import shutil
    import tempfile
    import numpy as np
    from PIL import Image
    from scripts.build_field_index import build_index

    with tempfile.TemporaryDirectory() as tmp:
        tmp_idx = os.path.join(tmp, "species_index.npz")
        shutil.copy2("assets/ai/species_index.npz", tmp_idx)

        field_dir = os.path.join(tmp, "field_photos", "bison-bonasus")
        common_dir = os.path.join(tmp, "common_species", "columba-livia")
        os.makedirs(field_dir, exist_ok=True)
        os.makedirs(common_dir, exist_ok=True)
        Image.new("RGB", (120, 120), (100, 80, 60)).save(os.path.join(field_dir, "wild1.jpg"))
        Image.new("RGB", (120, 120), (130, 130, 140)).save(os.path.join(common_dir, "pigeon1.jpg"))

        stats = build_index(index_path=tmp_idx, field_photos_dir=os.path.join(tmp, "field_photos"), common_dir=os.path.join(tmp, "common_species"))
        assert stats["added_field_photos"] == 1
        assert stats["common_prototypes"] == 1
        with np.load(tmp_idx) as reloaded:
            assert reloaded["common_embeddings"].shape == (1, 1000)


