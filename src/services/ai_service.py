import json
import os
import re
import threading
from typing import Dict, Any, Optional, List, Tuple
from PIL import Image
from ..database.db import db_manager
from ..domain_constants import (
    REGION_SEARCH_ROOTS,
    canonicalize_region,
    normalize_search_text,
)
from ..utils import get_assets_dir

try:
    import numpy as np
except ImportError:  # pragma: no cover - graceful fallback if numpy missing
    np = None  # type: ignore

_ASSETS_DIR = get_assets_dir()
MODEL_PATH = os.path.join(_ASSETS_DIR, "ai", "mobilenetv3_large.onnx")
INDEX_PATH = os.path.join(_ASSETS_DIR, "ai", "species_index.npz")
COMMON_CATALOG_PATH = os.path.join(_ASSETS_DIR, "ai", "common_species", "catalog.json")

if np is not None:
    MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32).reshape(1, 3, 1, 1)
    STD = np.array([0.229, 0.224, 0.225], dtype=np.float32).reshape(1, 3, 1, 1)
else:
    MEAN = None
    STD = None

# Порог отсечения нерелевантных объектов / фона (Out-of-Distribution) для L2-эмбеддингов MobileNetV3
OOD_SIM_THRESHOLD = 0.51

STOP_WORDS = {
    "и", "в", "во", "на", "с", "со", "по", "у", "к", "ко", "о", "об", "за", "от", "до", "из", "изо", "без",
    "под", "над", "для", "при", "про", "как", "так", "это", "то", "или", "не",
    "же", "бы", "ли", "только", "очень", "самый", "самое", "самая", "вид", "виды", "виде"
}


def clean_stem(w: str) -> str:
    w = w.lower().strip(",.?!;:'\"()[]{}—–-")
    for sfx in ('ейшего', 'ейший', 'ейшая', 'ейшие', 'ому', 'ему', 'ыми', 'ими', 'ого', 'его',
                'очка', 'очки', 'очек', 'очок', 'ка', 'ки', 'ку', 'ке', 'ок', 'ек',
                'ых', 'их', 'ая', 'яя', 'ое', 'ее', 'ый', 'ий', 'ой', 'ами', 'ями',
                'ах', 'ях', 'ов', 'ев', 'ей', 'ам', 'ям', 'ом', 'ем', 'а', 'е', 'и', 'й', 'о', 'у', 'ы', 'ь', 'я'):
        if len(w) > 3 and w.endswith(sfx):
            w = w[:-len(sfx)]
            break
    return w


class AIService:
    """
    Интеллектуальный биологический сервис на Python:
    - Локальное компьютерное зрение (ONNX Runtime эмбеддер, L2 косинусный поиск k-NN по 515 видам)
    - Монотонная калибровка уверенности и OOD-фильтр (отсечение бытовых предметов / пустого фона)
    - Определение видов по морфологическим признакам и следам жизнедеятельности
    """
    def __init__(self):
        self._lock = threading.Lock()
        self._session = None
        self._index: Optional[Dict[str, Any]] = None
        self._common_catalog: Optional[List[Dict[str, Any]]] = None
        self._last_embed_key: Optional[Tuple[str, int]] = None
        self._last_embed_vec: Any = None

    def _get_common_catalog(self) -> List[Dict[str, Any]]:
        if self._common_catalog is not None:
            return self._common_catalog
        with self._lock:
            if self._common_catalog is None:
                if os.path.exists(COMMON_CATALOG_PATH):
                    try:
                        with open(COMMON_CATALOG_PATH, "r", encoding="utf-8") as f:
                            self._common_catalog = json.load(f)
                    except Exception:
                        self._common_catalog = []
                else:
                    self._common_catalog = []
            return self._common_catalog

    @staticmethod
    def _compute_context_boost(sp: Dict[str, Any], region: Optional[str], month: Optional[int]) -> float:
        """
        Мягкий контекстный скоринг по региону Беларуси и месяцу активности:
        не ломает явное визуальное совпадение, но помогает разрешить спорные случаи.
        """
        boost = 0.0
        if region and region != "all":
            canon = canonicalize_region(region)
            root = REGION_SEARCH_ROOTS.get(canon or "", normalize_search_text(region)[:4])
            dist_str = normalize_search_text(" ".join(sp.get("distribution_rb") or []))
            if root and root in dist_str:
                boost += 0.035
            else:
                boost -= 0.025

        if month is not None and 1 <= month <= 12:
            months = sp.get("phenology_months") or []
            if months:
                if month in months:
                    boost += 0.025
                else:
                    boost -= 0.020
        return boost

    def _match_common_species_text(self, query: str) -> Optional[Dict[str, Any]]:
        q = normalize_search_text(query or "")
        if not q:
            return None
        for item in self._get_common_catalog():
            names = [
                normalize_search_text(item.get("name_ru") or ""),
                normalize_search_text(item.get("name_be") or ""),
                normalize_search_text(item.get("name_lat") or ""),
            ]
            if any(n and (n in q or (len(q) >= 4 and q in n)) for n in names):
                return item
        return None

    def _get_vision_session(self):
        if np is None:
            return None
        if self._session is not None:
            return self._session
        with self._lock:
            if self._session is None and os.path.exists(MODEL_PATH):
                try:
                    import onnxruntime as ort
                    opts = ort.SessionOptions()
                    opts.intra_op_num_threads = 2
                    opts.inter_op_num_threads = 1
                    self._session = ort.InferenceSession(
                        MODEL_PATH,
                        sess_options=opts,
                        providers=['CPUExecutionProvider'],
                    )
                except Exception:
                    self._session = None
            return self._session

    def _get_vector_index(self) -> Optional[Dict[str, Any]]:
        if np is None:
            return None
        if self._index is not None:
            return self._index
        with self._lock:
            if self._index is None and os.path.exists(INDEX_PATH):
                try:
                    with np.load(INDEX_PATH) as z:
                        unpacked: Dict[str, Any] = {}
                        for key in z.files:
                            val = z[key]
                            if key in ("ids", "proto_ids", "common_ids"):
                                unpacked[key] = [str(x) for x in val]
                            else:
                                unpacked[key] = np.asarray(val, dtype=np.float32)
                        self._index = unpacked
                except Exception:
                    self._index = None
            return self._index

    def _compute_image_embedding(self, session, image_path: str):
        abs_path = os.path.abspath(image_path)
        mtime_ns = os.stat(abs_path).st_mtime_ns
        cache_key = (abs_path, mtime_ns)
        with self._lock:
            if self._last_embed_key == cache_key and self._last_embed_vec is not None:
                return self._last_embed_vec

        with Image.open(abs_path) as img:
            img_rgb = img.convert('RGB').resize((224, 224), Image.Resampling.BILINEAR)
            arr = (np.transpose(np.array(img_rgb, dtype=np.float32) / 255.0, (2, 0, 1))[np.newaxis, ...] - MEAN) / STD
            input_name = session.get_inputs()[0].name
            raw_out = session.run(None, {input_name: arr.astype(np.float32)})[0][0]
            norm = np.linalg.norm(raw_out)
            query_vec = raw_out / norm if norm > 1e-6 else raw_out

        with self._lock:
            self._last_embed_key = cache_key
            self._last_embed_vec = query_vec
        return query_vec

    @staticmethod
    def _calibrate_visual_confidence(raw_sim: float) -> float:
        """
        Монотонное преобразование косинусного сходства MobileNetV3 в вероятность [0.15 .. 0.97].
        - raw_sim < 0.51 (шум/бытовые объекты/однородный фон): 0.15 .. 0.45
        - raw_sim 0.51 .. 0.96 (полевые и эталонные кадры видов): 0.46 .. 0.97
        """
        if raw_sim < OOD_SIM_THRESHOLD:
            ratio = max(0.0, raw_sim) / OOD_SIM_THRESHOLD
            return round(0.15 + ratio * 0.29, 2)
        norm = min(1.0, (raw_sim - OOD_SIM_THRESHOLD) / (0.96 - OOD_SIM_THRESHOLD))
        return round(0.46 + norm * 0.51, 2)

    def identify_by_image(
        self,
        image_path: str,
        hint: Optional[str] = None,
        taxon_filter: Optional[str] = None,
        language: str = "ru",
        region: Optional[str] = None,
        month: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Локальное распознавание фотографии через векторный эмбеддер ONNX.
        Поддерживает мультимодальное уточнение (фото + морфологические признаки или таксон).
        """
        is_be = (language == "be")
        hint_clean = (hint or "").strip()
        session = self._get_vision_session()
        index = self._get_vector_index()

        # Честная деградация без ONNX: не ищем по имени файла "IMG_1234.jpg"
        if not session or not index or not os.path.exists(image_path):
            if hint_clean:
                return self.identify_species(hint=hint_clean, taxon_filter=taxon_filter, language=language)
            all_species = db_manager.get_species()
            fallback_sp = all_species[0]
            return {
                "species_id": fallback_sp["id"],
                "name_ru": fallback_sp["name_ru"],
                "name_be": fallback_sp["name_be"],
                "name_lat": fallback_sp["name_lat"],
                "category": fallback_sp["category"],
                "confidence": 0.0,
                "is_uncertain": True,
                "is_confident": False,
                "is_ood": True,
                "status": "engine_unavailable",
                "status_title": (
                    "Лакальны модуль камп'ютарнага зроку недаступны"
                    if is_be
                    else "Локальный модуль компьютерного зрения недоступен"
                ),
                "top_candidates": [],
                "warning": (
                    "Усталюйце пакеты onnxruntime і numpy для распазнавання па фота або апішыце прыкметы тэкстам."
                    if is_be
                    else "Установите пакеты onnxruntime и numpy для распознавания по фотографии или опишите признаки текстом."
                ),
                "distinguishing_features": (
                    "Візуальны індэкс не загружаны."
                    if is_be
                    else "Визуальный индекс не загружен."
                ),
                "track_comment": None,
                "habitat": fallback_sp.get("habitat", ""),
                "image_url": fallback_sp.get("image_url", ""),
                "analyzed_image_path": image_path,
            }

        try:
            query_vec = self._compute_image_embedding(session, image_path)

            ids = index['ids']

            if 'proto_embeddings' in index and 'proto_ids' in index:
                proto_embs = index['proto_embeddings']
                proto_ids = index['proto_ids']
                proto_sims = np.dot(proto_embs, query_vec)

                species_proto_sim = {}
                for p_idx, p_id in enumerate(proto_ids):
                    s = float(proto_sims[p_idx])
                    if p_id not in species_proto_sim or s > species_proto_sim[p_id]:
                        species_proto_sim[p_id] = s

                centroids = index['embeddings']
                centroid_sims = np.dot(centroids, query_vec)

                sims_dict = {}
                for idx_sp, sp_id in enumerate(ids):
                    p_sim = species_proto_sim.get(sp_id, float(centroid_sims[idx_sp]))
                    c_sim = float(centroid_sims[idx_sp])
                    sims_dict[sp_id] = 0.75 * p_sim + 0.25 * c_sim
            else:
                embeddings = index['embeddings']
                sims_raw = np.dot(embeddings, query_vec)
                sims_dict = {sp_id: float(sims_raw[i]) for i, sp_id in enumerate(ids)}

            k_intent, t_intent, tokens = self._extract_biology_intent(hint_clean) if hint_clean else (None, None, [])

            species_by_id = {s["id"]: s for s in db_manager.get_species()}
            scored_candidates = []
            for sp_id in ids:
                sp = species_by_id.get(sp_id)
                if not sp:
                    continue

                vis_sim = float(sims_dict.get(sp_id, 0.0))
                final_score = vis_sim

                if taxon_filter and taxon_filter != "all":
                    sp_taxon = sp.get("taxon_group")
                    sp_kingdom = sp.get("kingdom")
                    norm_filter = "fish" if taxon_filter == "fishes" else taxon_filter
                    if norm_filter in ["mammals", "birds", "insects", "reptiles", "amphibians", "fish"]:
                        if sp_taxon != norm_filter:
                            final_score -= 1.0
                    elif norm_filter in ["plants", "fungi"]:
                        if sp_kingdom != norm_filter:
                            final_score -= 1.0

                morph_boost = 0.0
                if hint_clean:
                    morph_sc = self._score_species_morphology(sp, hint_clean, k_intent, t_intent, tokens)
                    morph_boost = (morph_sc / 50.0) * 0.40
                    final_score += morph_boost

                ctx_boost = self._compute_context_boost(sp, region, month)
                final_score += ctx_boost

                scored_candidates.append({
                    "score": final_score,
                    "vis_sim": vis_sim,
                    "morph_boost": morph_boost,
                    "species": sp
                })

            scored_candidates.sort(key=lambda x: x["score"], reverse=True)

            best_item = scored_candidates[0]
            matched = best_item["species"]
            best_vis_sim = best_item["vis_sim"]

            # Проверка на обычный (не-краснокнижный) вид в индексе common_embeddings
            common_match: Optional[Dict[str, Any]] = None
            if (
                'common_embeddings' in index
                and 'common_ids' in index
                and len(index['common_embeddings']) > 0
                and best_item["morph_boost"] <= 0.10
            ):
                common_sims = np.dot(index['common_embeddings'], query_vec)
                c_idx = int(np.argmax(common_sims))
                max_common_sim = float(common_sims[c_idx])
                if max_common_sim >= OOD_SIM_THRESHOLD and max_common_sim > best_vis_sim + 0.03:
                    cid = str(index['common_ids'][c_idx])
                    common_match = next((c for c in self._get_common_catalog() if c["id"] == cid), None)

            is_common = common_match is not None
            is_ood = (not is_common) and (best_vis_sim < OOD_SIM_THRESHOLD) and (best_item["morph_boost"] <= 0.10)

            top_candidates = []
            for cand in scored_candidates[:4]:
                sp_cand = cand["species"]
                base_conf = self._calibrate_visual_confidence(cand["vis_sim"])
                if hint_clean and cand["morph_boost"] > 0:
                    c_conf = min(0.98, round(base_conf + min(0.28, cand["morph_boost"] * 0.55), 2))
                else:
                    c_conf = base_conf

                top_candidates.append({
                    "id": sp_cand["id"],
                    "name_ru": sp_cand["name_ru"],
                    "name_be": sp_cand["name_be"],
                    "name_lat": sp_cand["name_lat"],
                    "category": sp_cand["category"],
                    "confidence": c_conf,
                    "image_url": sp_cand["image_url"],
                    "habitat": sp_cand.get("habitat", "")
                })

            primary_conf = top_candidates[0]["confidence"] if top_candidates else 0.25
            second_conf = top_candidates[1]["confidence"] if len(top_candidates) > 1 else 0.0

            is_uncertain = is_common or is_ood or (primary_conf < 0.70) or ((primary_conf - second_conf) < 0.04)
            status = "common_species" if is_common else ("out_of_domain" if is_ood else ("uncertain" if is_uncertain else "confirmed"))

            category_warnings = {
                "I": (
                    "КРАЙНЯЯ СТУПЕНЬ ПАГРОЗЫ (I катэгорыя, CR)! Від на мяжы знікнення. Любое выняцце або пашкоджанне строга караецца законам."
                    if is_be
                    else "КРАЙНЯЯ СТЕПЕНЬ УГРОЗЫ (I Категория, CR)! Вид на грани исчезновения. Любое изъятие или повреждение строго наказуемо законом."
                ),
                "II": (
                    "ВЫСОКІ АХОЎНЫ СТАТУС (II катэгорыя, EN)! Знікаючы від фаўны/флоры Беларусі."
                    if is_be
                    else "ВЫСОКИЙ ОХРАННЫЙ СТАТУС (II Категория, EN)! Исчезающий вид фауны/флоры Беларуси."
                ),
                "III": (
                    "УРАЗЛІВЫ ВІД (III катэгорыя, VU)! Рэдкі від прыроды Беларусі. Не турбуйце і не зрывайце."
                    if is_be
                    else "УЯЗВИМЫЙ ВИД (III Категория, VU)! Редкий вид природы Беларуси. Не беспокойте и не срывайте."
                ),
                "IV": (
                    "ВІД ПАД НАЗІРАННЕМ (IV катэгорыя, NT)! Патэнцыйна ўразлівы від у пастаянным маніторынгу."
                    if is_be
                    else "ВИД ПОД НАБЛЮДЕНИЕМ (IV Категория, NT)! Потенциально уязвимый вид, включенный в постоянный мониторинг."
                ),
            }

            if is_common and common_match is not None:
                c_name = common_match["name_be"] if is_be else common_match["name_ru"]
                c_note = common_match["note_be"] if is_be else common_match["note_ru"]
                status_title = (
                    f"Гэта звычайны від ({c_name}), не занесены ў Чырвоную кнігу"
                    if is_be
                    else f"Похоже на обычный вид ({c_name}), не занесённый в Красную книгу"
                )
                features_desc = c_note
            elif is_ood:
                status_title = (
                    "Аб'ект на здымку не распазнаны як від Чырвонай кнігі Беларусі"
                    if is_be
                    else "Объект на снимке не распознан как вид Красной книги Беларуси"
                )
                features_desc = (
                    f"Нізкае візуальнае падабенства ({int(primary_conf * 100)}%). "
                    "Сфатаграфуйце расліну ці жывёлу бліжэй пры дзённым святле або ўдакладніце прыкметы."
                    if is_be
                    else (
                        f"Низкое визуальное сходство ({int(primary_conf * 100)}%). "
                        "Сфотографируйте растение или животное крупнее при дневном свете или уточните признаки."
                    )
                )
            else:
                status_title = (
                    ("Нейрасетка не ўпэўненая: знойдзена некалькі падобных варыянтаў" if is_be else "Нейросеть не уверена: найдено несколько похожих вариантов")
                    if is_uncertain
                    else ("Від вызначаны з высокай упэўненасцю" if is_be else "Вид определен с высокой уверенностью")
                )
                features_desc = (
                    f"Лакальны ШІ вызначыў падабенства {int(primary_conf * 100)}% па ключавых візуальных прыкметах."
                    if is_be
                    else f"Локальный ИИ определил сходство {int(primary_conf * 100)}% по ключевым визуальным признакам."
                )
                if hint_clean:
                    features_desc += (
                        f" Улічаны марфалагічныя прыкметы: '{hint_clean}'."
                        if is_be
                        else f" Учтены морфологические признаки: '{hint_clean}'."
                    )

            return {
                "species_id": matched["id"],
                "name_ru": matched["name_ru"],
                "name_be": matched["name_be"],
                "name_lat": matched["name_lat"],
                "category": matched["category"],
                "confidence": primary_conf,
                "is_uncertain": is_uncertain,
                "is_confident": not is_uncertain,
                "is_ood": is_ood,
                "is_common": is_common,
                "common_species": common_match,
                "status": status,
                "status_title": status_title,
                "top_candidates": top_candidates,
                "warning": category_warnings.get(
                    matched["category"],
                    "Ахоўваецца Чырвонай кнігай Рэспублікі Беларусь." if is_be else "Охраняется Красной книгой Республики Беларусь.",
                ),
                "distinguishing_features": features_desc,
                "track_comment": None,
                "habitat": matched["habitat"],
                "image_url": matched["image_url"],
                "analyzed_image_path": image_path
            }
        except Exception:
            if hint_clean:
                return self.identify_species(hint=hint_clean, taxon_filter=taxon_filter, language=language)
            all_species = db_manager.get_species()
            fallback_sp = all_species[0]
            return {
                "species_id": fallback_sp["id"],
                "name_ru": fallback_sp["name_ru"],
                "name_be": fallback_sp["name_be"],
                "name_lat": fallback_sp["name_lat"],
                "category": fallback_sp["category"],
                "confidence": 0.0,
                "is_uncertain": True,
                "is_confident": False,
                "is_ood": True,
                "status": "invalid_image",
                "status_title": "Не ўдалося прачытаць файл выявы" if is_be else "Не удалось прочитать файл изображения",
                "top_candidates": [],
                "warning": (
                    "Праверце фармат фатаграфіі (JPG, PNG, WEBP) і паспрабуйце зноў."
                    if is_be
                    else "Проверьте формат фотографии (JPG, PNG, WEBP) и попробуйте снова."
                ),
                "distinguishing_features": (
                    "Пашкоджаны або непадтрымліваемы графічны файл."
                    if is_be
                    else "Поврежденный или неподдерживаемый графический файл."
                ),
                "track_comment": None,
                "habitat": fallback_sp.get("habitat", ""),
                "image_url": fallback_sp.get("image_url", ""),
                "analyzed_image_path": image_path,
            }

    def _extract_biology_intent(self, query: str) -> Tuple[Optional[str], Optional[str], List[str]]:
        q = query.lower()
        kingdom = None
        taxon = None

        if any(k in q for k in ["насеком", "жук", "бабочк", "гусениц", "стрекоз", "шмел", "короед", "усач", "бронзовк", "плавунец"]):
            kingdom = "animals"
            taxon = "insects"
        elif any(k in q for k in ["птиц", "перья", "клюв", "крыл", "гнезд", "полет", "сова", "аист", "орлан", "беркут", "неясыт", "кулик"]):
            kingdom = "animals"
            taxon = "birds"
        elif any(k in q for k in ["рыб", "чешу", "плавник", "жабр", "стерляд", "лосос", "форел", "хариус"]):
            kingdom = "animals"
            taxon = "fish"
        elif any(k in q for k in ["рептили", "пресмыкающ", "зме", "черепах", "медянк"]):
            kingdom = "animals"
            taxon = "reptiles"
        elif any(k in q for k in ["земноводн", "амфиби", "жаб", "лягушк", "тритон"]):
            kingdom = "animals"
            taxon = "amphibians"
        elif any(k in q for k in ["млекопитающ", "звер", "шерст", "копыт", "хищник", "рысь", "медвед", "зубр", "грызун", "соня", "барсук"]):
            kingdom = "animals"
            taxon = "mammals"
        elif any(k in q for k in ["растен", "цветок", "цветк", "трав", "дерев", "папоротник", "мох", "кустарник", "ягод", "орхиде", "башмач"]):
            kingdom = "plants"
        elif any(k in q for k in ["гриб", "лишайник", "трутовик", "мицели", "шляпк"]):
            kingdom = "fungi"

        if not kingdom and "животн" in q:
            kingdom = "animals"

        raw_tokens = re.findall(r'[а-яёa-z0-9]+', q)
        tokens = [clean_stem(t) for t in raw_tokens if t not in STOP_WORDS and len(t) > 2]
        return kingdom, taxon, tokens

    def _score_species_morphology(self, sp: dict, query: str, kingdom_intent: Optional[str], taxon_intent: Optional[str], tokens: List[str], is_track: bool = False) -> float:
        if kingdom_intent and sp.get("kingdom") != kingdom_intent:
            return -100.0

        score = 0.0
        if taxon_intent:
            if sp.get("taxon_group") == taxon_intent:
                score += 25.0
            else:
                score -= 15.0

        q_lower = query.lower()
        is_large = any(w in q_lower for w in ["больш", "крупн", "гигант", "огромн", "тяжел", "массивн"])
        is_small = any(w in q_lower for w in ["маленьк", "мелк", "крошечн", "карлик"])

        full_text = " ".join([
            sp.get("name_ru", ""),
            sp.get("name_be", ""),
            sp.get("name_lat", ""),
            sp.get("description_ru", "") or "",
            sp.get("morphology", "") or "",
            sp.get("habitat", "") or ""
        ]).lower()

        if is_large:
            if taxon_intent == "insects":
                if sp.get("id") == "lucanus-cervus":
                    score += 35.0
            elif sp.get("id") == "bison-bonasus":
                score += 35.0
            elif sp.get("id") == "ursus-arctos":
                score += 30.0
            elif sp.get("id") in ["lynx-lynx", "haliaeetus-albicilla", "aquila-chrysaetos", "equus-przewalskii"]:
                score += 25.0
            elif any(m in full_text for m in ["крупнейш", "массивн", "тяжел", "гигантск", "мощн"]):
                score += 15.0

        if is_small:
            if any(m in full_text for m in ["мелк", "крошечн", "карликов", "миниатюрн"]):
                score += 20.0

        if is_track:
            if any(k in q_lower for k in ["копыт", "круглый след", "рогат"]) and sp.get("id") == "bison-bonasus":
                score += 45.0
            elif any(k in q_lower for k in ["кошач", "кисточк", "без когтей"]) and sp.get("id") == "lynx-lynx":
                score += 45.0
            elif any(k in q_lower for k in ["когти", "лап", "пясть"]) and sp.get("id") == "ursus-arctos":
                score += 40.0

        if tokens:
            ru_lower = normalize_search_text(sp.get("name_ru", ""))
            be_lower = normalize_search_text(sp.get("name_be", ""))
            lat_lower = normalize_search_text(sp.get("name_lat", ""))
            morph_lower = normalize_search_text(sp.get("morphology", "") or "")
            desc_lower = normalize_search_text(sp.get("description_ru", "") or "")

            for tok in tokens:
                if not tok:
                    continue
                tok_n = normalize_search_text(tok)
                if tok_n in ru_lower:
                    score += 30.0
                elif tok_n in be_lower:
                    score += 25.0
                elif tok_n in lat_lower:
                    score += 20.0

                if tok_n in morph_lower:
                    score += 12.0
                if tok_n in desc_lower:
                    score += 8.0

        return score

    def identify_species(
        self,
        image_path: Optional[str] = None,
        hint: Optional[str] = None,
        taxon_filter: Optional[str] = None,
        is_track: bool = False,
        language: str = "ru",
        region: Optional[str] = None,
        month: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Идентификация вида по фото через локальный ИИ, либо по текстовым признакам / следам.
        """
        if image_path and os.path.exists(image_path):
            return self.identify_by_image(
                image_path,
                hint=hint,
                taxon_filter=taxon_filter,
                language=language,
                region=region,
                month=month,
            )

        is_be = (language == "be")

        all_species = db_manager.get_species()
        hint_clean = (hint or "").lower().strip()

        # Проверка явного упоминания обычного (не-краснокнижного) вида Беларуси
        common_match = self._match_common_species_text(hint_clean)
        if common_match is not None and not any(
            (s["name_ru"].lower() in hint_clean or s["name_be"].lower() in hint_clean)
            for s in all_species
        ):
            c_name = common_match["name_be"] if is_be else common_match["name_ru"]
            c_note = common_match["note_be"] if is_be else common_match["note_ru"]
            return {
                "species_id": all_species[0]["id"],
                "name_ru": common_match["name_ru"],
                "name_be": common_match["name_be"],
                "name_lat": common_match["name_lat"],
                "category": "—",
                "confidence": 0.85,
                "is_uncertain": True,
                "is_confident": False,
                "is_ood": False,
                "is_common": True,
                "common_species": common_match,
                "status": "common_species",
                "status_title": (
                    f"Гэта звычайны від ({c_name}), не занесены ў Чырвоную кнігу"
                    if is_be
                    else f"Похоже на обычный вид ({c_name}), не занесённый в Красную книгу"
                ),
                "top_candidates": [],
                "warning": (
                    "Від не патрабуе асаблівай аховы Чырвонай кнігі Рэспублікі Беларусь."
                    if is_be
                    else "Вид не включён в Красную книгу Республики Беларусь."
                ),
                "distinguishing_features": c_note,
                "track_comment": None,
                "habitat": "",
                "image_url": "",
            }

        k_intent, t_intent, tokens = self._extract_biology_intent(hint_clean)
        norm_filter = "fish" if taxon_filter == "fishes" else taxon_filter

        scored_candidates = []
        for sp in all_species:
            if norm_filter and norm_filter != "all":
                if norm_filter in ("mammals", "birds", "insects", "reptiles", "amphibians", "fish", "invertebrates"):
                    if sp.get("taxon_group") != norm_filter:
                        continue
                elif norm_filter in ("plants", "fungi", "animals"):
                    if sp.get("kingdom") != norm_filter:
                        continue
            sc = self._score_species_morphology(sp, hint_clean, k_intent, t_intent, tokens, is_track=is_track)
            if sc > 0:
                sc += self._compute_context_boost(sp, region, month) * 100.0
                scored_candidates.append((sc, sp))

        scored_candidates.sort(key=lambda x: x[0], reverse=True)

        if not scored_candidates:
            matched = all_species[0]
            confidence = 0.25
            is_uncertain = True
            is_ood = True
            top_candidates = []
        else:
            is_ood = False
            top_score = scored_candidates[0][0]
            matched = scored_candidates[0][1]

            confidence = min(0.96, max(0.45, round(0.50 + (top_score / 120.0) * 0.46, 2)))
            second_score = scored_candidates[1][0] if len(scored_candidates) > 1 else 0.0

            is_uncertain = (top_score < 34.0) or ((top_score - second_score) < 7.0)

            top_candidates = []
            for sc, sp_cand in scored_candidates[:4]:
                c_conf = min(0.96, max(0.40, round(0.42 + (sc / 120.0) * 0.54, 2)))
                top_candidates.append({
                    "id": sp_cand["id"],
                    "name_ru": sp_cand["name_ru"],
                    "name_be": sp_cand["name_be"],
                    "name_lat": sp_cand["name_lat"],
                    "category": sp_cand["category"],
                    "confidence": c_conf,
                    "image_url": sp_cand["image_url"],
                    "habitat": sp_cand.get("habitat", "")
                })

        category_warnings = {
            "I": (
                "КРАЙНЯЯ СТУПЕНЬ ПАГРОЗЫ (I катэгорыя, CR)! Від знаходзіцца на мяжы поўнага знікнення на тэрыторыі Беларусі. Любое выняцце строга караецца законам."
                if is_be
                else "КРАЙНЯЯ СТЕПЕНЬ УГРОЗЫ (I Категория, CR)! Вид находится на грани полного исчезновения с территории Беларуси. Любое изъятие строго наказуемо."
            ),
            "II": (
                "ВЫСОКІ АХОЎНЫ СТАТУС (II катэгорыя, EN)! Знікаючы від фаўны/флоры Беларусі."
                if is_be
                else "ВЫСОКИЙ ОХРАННЫЙ СТАТУС (II Категория, EN)! Исчезающий вид фауны/флоры Беларуси."
            ),
            "III": (
                "УРАЗЛІВЫ ВІД (III катэгорыя, VU)! Рэдкі від Беларусі. Не забірайце асобіну з прыроднага асяроддзя."
                if is_be
                else "УЯЗВИМЫЙ ВИД (III Категория, VU)! Редкий вид Беларуси. Не изымайте особь из естественной среды."
            ),
            "IV": (
                "ВІД ПАД НАЗІРАННЕМ (IV катэгорыя, NT)! Патэнцыйна ўразлівы від пад пастаянным дзяржаўным маніторынгам."
                if is_be
                else "ВИД ПОД НАБЛЮДЕНИЕМ (IV Категория, NT)! Потенциально уязвимый вид под постоянным государственным мониторингом."
            ),
        }

        look_alike = matched.get("look_alike_species")
        if is_be:
            distinguishing_note = (
                f"Увага: звярніце ўвагу на адрозненні ад падобных відаў: {look_alike}"
                if look_alike
                else "Характэрны від, цяжка зблытаць з іншымі."
            )
        else:
            distinguishing_note = (
                f"Внимание: обратите внимание на отличия от похожих видов: {look_alike}"
                if look_alike
                else "Характерный вид, трудно спутать с другими."
            )

        track_comment = None
        if is_track:
            if matched["id"] == "bison-bonasus":
                track_comment = (
                    "Выяўлены характэрны буйны круглявы след парнакапытнага (14-18 см). Адпавядае даросламу Еўрапейскаму зубру."
                    if is_be
                    else "Обнаружен характерный крупный округлый след парнокопытного (14-18 см). Соответствует взрослому Европейскому зубру."
                )
            elif matched["id"] == "lynx-lynx":
                track_comment = (
                    "Круглявы адбітак лапы без адзнак кіпцюроў (кіпцюры ўцяжныя), дыяметр 7-10 см. Паказвае на Еўрапейскую рысь."
                    if is_be
                    else "Круглый отпечаток лапы без отметин когтей (когти втяжные), диаметр 7-10 см. Указывает на Европейскую рысь."
                )
            else:
                track_comment = (
                    "Адбітак даследаваны: форма паказвае на рэдкага ляснога насельніка фаўны Беларусі."
                    if is_be
                    else "Отпечаток исследован: форма указывает на редкого лесного обитателя фауны Беларуси."
                )

        if is_ood:
            status = "out_of_domain"
            status_title = (
                "Па зададзеным апісанні супадзенняў не знойдзена"
                if is_be
                else "По заданному описанию совпадений не найдено"
            )
            distinguishing_note = (
                "Удакладніце афарбоўку, памер, біятоп (лес, балота, рака) або таксон."
                if is_be
                else "Уточните окраску, размер, биотоп (лес, болото, река) или таксон."
            )
        else:
            status = "uncertain" if is_uncertain else "confirmed"
            status_title = (
                ("Нейрасетка не ўпэўненая: знойдзена некалькі падобных варыянтаў" if is_be else "Нейросеть не уверена: найдено несколько похожих вариантов")
                if is_uncertain
                else ("Від вызначаны з высокай упэўненасцю" if is_be else "Вид определен с высокой уверенностью")
            )

        return {
            "species_id": matched["id"],
            "name_ru": matched["name_ru"],
            "name_be": matched["name_be"],
            "name_lat": matched["name_lat"],
            "category": matched["category"],
            "confidence": confidence,
            "is_uncertain": is_uncertain,
            "is_confident": not is_uncertain,
            "is_ood": is_ood,
            "status": status,
            "status_title": status_title,
            "top_candidates": top_candidates,
            "warning": category_warnings.get(
                matched["category"],
                "Ахоўваецца Чырвонай кнігай Рэспублікі Беларусь." if is_be else "Охраняется Красной книгой Республики Беларусь.",
            ),
            "distinguishing_features": distinguishing_note,
            "track_comment": track_comment,
            "habitat": matched["habitat"],
            "image_url": matched["image_url"]
        }


ai_service = AIService()
