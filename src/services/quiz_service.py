import json
import os
import random
import re
import threading
from typing import List, Dict, Any, Optional
from ..database.db import db_manager
from ..database.species_be_data import (
    TAXON_TRANSLATIONS,
    REGION_TRANSLATIONS_BE,
    PARK_TRANSLATIONS_BE,
    SPECIES_BE_TRANSLATIONS,
)
from ..utils import get_assets_dir

RECOGNIZABLE_PHOTO_GROUPS = {
    "mammals", "birds", "reptiles", "amphibians",
    "fish", "vascular_plants", "mushrooms", "insects"
}

BIOTOPE_LABELS = {
    "forest": (
        "Лесная экосистема и дубравы",
        "Лясная экасістэма і дубровы",
    ),
    "aquatic": (
        "Реки, протоки и чистые озёра",
        "Рэкі, пратокі і чыстыя азёры",
    ),
    "wetland": (
        "Верховые и низинные болота",
        "Вярховыя і нізінныя балоты",
    ),
    "meadow": (
        "Пойменные луга и открытые суходолы",
        "Поймавыя лугі і адкрытыя сухадолы",
    ),
}

MONTHS_SHORT_RU = ["", "янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"]
MONTHS_SHORT_BE = ["", "сту", "лют", "сак", "кра", "май", "чэр", "ліп", "жні", "вер", "кас", "ліс", "сне"]


class QuizSession:
    """
    Изолированная пользовательская сессия викторин и интерактивных игр.
    Позволяет десяткам учеников одновременно проходить тесты и тренажёры в Web-режиме (--web),
    не перезаписывая баллы, серии и наборы заданий друг друга.
    """
    def __init__(self, service: "QuizService"):
        self._service = service
        self.current_score: int = 0
        self.total_answered: int = 0
        self.max_possible_score: int = 0
        self.current_streak: int = 0
        self.max_streak: int = 0
        self.active_category: str = "tournament"
        self.session_quizzes: List[Dict[str, Any]] = []

    def reset_score(self) -> None:
        self.current_score = 0
        self.total_answered = 0
        self.max_possible_score = 0
        self.current_streak = 0
        self.max_streak = 0

    def start(self, category_id: str = "tournament", limit: int = 10) -> List[Dict[str, Any]]:
        self.reset_score()
        self.active_category = category_id
        self.session_quizzes = self._service.build_quiz_set(category_id=category_id, limit=limit)
        self.max_possible_score = len(self.session_quizzes)
        return self.session_quizzes

    def start_blitz(self, count: int = 10) -> List[Dict[str, Any]]:
        self.reset_score()
        self.active_category = "blitz"
        rounds = self._service.build_blitz_rounds(count=count)
        self.max_possible_score = len(rounds)
        return rounds

    def start_eco_pairs(self, rounds_count: int = 3) -> List[Dict[str, Any]]:
        self.reset_score()
        self.active_category = "eco_pairs"
        rounds = self._service.build_eco_pairs_rounds(rounds_count=rounds_count)
        self.max_possible_score = sum(len(r["left_items"]) for r in rounds)
        return rounds

    def start_detective(self, count: int = 5) -> List[Dict[str, Any]]:
        self.reset_score()
        self.active_category = "detective"
        cases = self._service.build_detective_cases(count=count)
        self.max_possible_score = len(cases) * 3
        return cases

    def record_game_step(self, points_earned: int, streak_ok: bool) -> None:
        self.total_answered += 1
        self.current_score += max(0, points_earned)
        if streak_ok:
            self.current_streak += 1
            if self.current_streak > self.max_streak:
                self.max_streak = self.current_streak
        else:
            self.current_streak = 0

    def check_answer(self, quiz_id: int, selected_index: int, language: str = "ru") -> Dict[str, Any]:
        target = next((q for q in self.session_quizzes if q["id"] == quiz_id), None)
        if not target:
            quizzes = db_manager.get_quizzes()
            target = next((q for q in quizzes if q["id"] == quiz_id), None)

        if not target:
            return {"is_correct": False, "explanation": "Вопрос не найден"}

        is_correct = (selected_index == target["correct_index"])
        self.total_answered += 1
        if is_correct:
            self.current_score += 1
            self.current_streak += 1
            if self.current_streak > self.max_streak:
                self.max_streak = self.current_streak
        else:
            self.current_streak = 0

        explanation = target["explanation_be"] if language == "be" else target["explanation_ru"]

        return {
            "is_correct": is_correct,
            "correct_index": target["correct_index"],
            "explanation": explanation,
            "current_score": self.current_score,
            "total_answered": self.total_answered,
            "streak": self.current_streak,
            "related_species_id": target.get("related_species_id")
        }

    def get_certificate_data(self, user_name: str, total_count: Optional[int] = None, language: str = "ru") -> Dict[str, Any]:
        score = self.current_score
        if total_count is not None:
            total = total_count
        elif self.max_possible_score > 0:
            total = self.max_possible_score
        else:
            total = max(self.total_answered, 1)
        total = max(total, 1)
        percentage = min(100, int((score / total) * 100))

        if percentage >= 90:
            rank_ru = "Эксперт заповедного дела Беларуси (I степень)"
            rank_be = "Эксперт запаведнай справы Беларусі (I ступень)"
            badge_title = "Высшая академическая степень" if language == "ru" else "Найвышэйшая акадэмічная ступень"
        elif percentage >= 70:
            rank_ru = "Хранитель природы Беларуси (II степень)"
            rank_be = "Захавальнік прыроды Беларусі (II ступень)"
            badge_title = "Отличные знания экологии" if language == "ru" else "Выдатныя веды экалогіі"
        elif percentage >= 50:
            rank_ru = "Полевой натуралист Беларуси (III степень)"
            rank_be = "Палявы натураліст Беларусі (III ступень)"
            badge_title = "Базовый квалификационный уровень" if language == "ru" else "Базавы кваліфікацыйны ўзровень"
        else:
            rank_ru = "Юный исследователь природы Беларуси"
            rank_be = "Юны даследчык прыроды Беларусі"
            badge_title = "Сертификат участника" if language == "ru" else "Сертыфікат удзельніка"

        name_display = user_name.strip() if user_name and user_name.strip() else ("Учащийся" if language == "ru" else "Вучань")

        return {
            "user_name": name_display,
            "score": f"{score} из {total}" if language == "ru" else f"{score} з {total}",
            "percentage": f"{percentage}%",
            "rank": rank_be if language == "be" else rank_ru,
            "badge_title": badge_title,
            "streak": self.max_streak,
            "correct_count": score,
            "total_count": total
        }


class QuizService:
    def __init__(self):
        self._cache_lock = threading.Lock()
        self._valid_photo_species_cache: Optional[List[Dict[str, Any]]] = None
        self._common_species_cache: Optional[List[Dict[str, Any]]] = None
        # Дефолтная сессия для обратной совместимости со старыми вызовами / unit-тестами
        self._default_session = QuizSession(self)

    def create_session(self) -> QuizSession:
        """Создает независимую пользовательскую сессию викторины или игры."""
        return QuizSession(self)

    # --- Обратная совместимость свойств дефолтной сессии ---
    @property
    def current_score(self) -> int:
        return self._default_session.current_score

    @current_score.setter
    def current_score(self, value: int) -> None:
        self._default_session.current_score = value

    @property
    def total_answered(self) -> int:
        return self._default_session.total_answered

    @total_answered.setter
    def total_answered(self, value: int) -> None:
        self._default_session.total_answered = value

    @property
    def current_streak(self) -> int:
        return self._default_session.current_streak

    @current_streak.setter
    def current_streak(self, value: int) -> None:
        self._default_session.current_streak = value

    @property
    def max_streak(self) -> int:
        return self._default_session.max_streak

    @max_streak.setter
    def max_streak(self, value: int) -> None:
        self._default_session.max_streak = value

    @property
    def active_category(self) -> str:
        return self._default_session.active_category

    @active_category.setter
    def active_category(self, value: str) -> None:
        self._default_session.active_category = value

    @property
    def session_quizzes(self) -> List[Dict[str, Any]]:
        return self._default_session.session_quizzes

    @session_quizzes.setter
    def session_quizzes(self, value: List[Dict[str, Any]]) -> None:
        self._default_session.session_quizzes = value

    def get_games(self, language: str = "ru") -> List[Dict[str, Any]]:
        """Возвращает 3 интерактивных игровых формата (не классические тесты A/B/C/D)."""
        is_ru = (language == "ru")
        return [
            {
                "id": "blitz",
                "is_game": True,
                "title": "Красная книга или обычный вид?" if is_ru else "Чырвоная кніга ці звычайны від?",
                "subtitle": "Блиц-сортировка двойников" if is_ru else "Бліц-сартаванне двайнікоў",
                "description": (
                    "Отличайте охраняемые виды Беларуси от частых обычных двойников по реальным полевым снимкам."
                    if is_ru else
                    "Адрознівайце ахоўныя віды Беларусі ад звычайных двайнікоў па рэальных палявых здымках."
                ),
                "icon": "VERIFIED_USER",
                "badge": "Игра • 10 раундов" if is_ru else "Гульня • 10 раўндаў",
            },
            {
                "id": "eco_pairs",
                "is_game": True,
                "title": "Экологические пары" if is_ru else "Экалагічныя пары",
                "subtitle": "Вид и природный биотоп" if is_ru else "Від і прыродны біятоп",
                "description": (
                    "Соединяйте редких обитателей с их природными экосистемами: дубравами, верховыми болотами, реками и лугами."
                    if is_ru else
                    "Злучайце рэдкіх насельнікаў з іх прыроднымі экасістэмамі: дубровамі, балотамі, рэкамі і лугамі."
                ),
                "icon": "HUB",
                "badge": "Игра • 12 связей" if is_ru else "Гульня • 12 сувязяў",
            },
            {
                "id": "detective",
                "is_game": True,
                "title": "Полевой детектив: 3 улики" if is_ru else "Палявы дэтэктыў: 3 доказы",
                "subtitle": "Расследование по признакам" if is_ru else "Расследаванне па прыкметах",
                "description": (
                    "Угадайте засекреченный вид по ареалу, морфологии и фотодоказательству: чем меньше открыто улик, тем выше балл."
                    if is_ru else
                    "Адгадайце засакрэчаны від па арэале, марфалогіі і фотадоказе: чым менш падказак, тым вышэйшы бал."
                ),
                "icon": "MANAGE_SEARCH",
                "badge": "Игра • до 15 баллов" if is_ru else "Гульня • да 15 балаў",
            },
        ]

    def get_categories(self, language: str = "ru") -> List[Dict[str, Any]]:
        is_ru = (language == "ru")
        return [
            {
                "id": "tournament",
                "title": "Большой эко-турнир" if is_ru else "Вялікі эка-турнір",
                "subtitle": "Смешанный олимпиадный режим" if is_ru else "Змешаны алімпіядны рэжым",
                "description": (
                    "Случайный микс из всех разделов Красной книги: фото-загадки, редкие звери и растения, следы и законы."
                    if is_ru else
                    "Выпадковы мікс з усіх раздзелаў Чырвонай кнігі: фота-загадкі, рэдкія звяры і расліны, сляды і законы."
                ),
                "icon": "MILITARY_TECH",
                "badge": "10 вопросов • Все форматы" if is_ru else "10 пытанняў • Усе фарматы"
            },
            {
                "id": "photo",
                "title": "Фото-определитель" if is_ru else "Фота-азначнік",
                "subtitle": "Узнай вид по фото" if is_ru else "Пазнай від па фота",
                "description": (
                    "Определяйте редких зверей, птиц, насекомых, грибы и растения Беларуси по реальным фотографиям."
                    if is_ru else
                    "Вызначайце рэдкіх звяроў, птушак, насякомых, грыбы і расліны Беларусі па рэальных фатаграфіях."
                ),
                "icon": "PHOTO_CAMERA",
                "badge": "Визуальный тест" if is_ru else "Візуальны тэст"
            },
            {
                "id": "animals",
                "title": "Звери и птицы" if is_ru else "Звяры і птушкі",
                "subtitle": "Фауна Беларуси" if is_ru else "Фаўна Беларусі",
                "description": "Млекопитающие и пернатые: рацион, повадки, сезонные миграции и зимовки." if is_ru else "Млекакормячыя і птушкі: рацыён, паводзіны і зімоўка.",
                "icon": "PETS",
                "badge": "Млекопитающие и птицы" if is_ru else "Звяры і птушкі"
            },
            {
                "id": "plants",
                "title": "Растения и грибы" if is_ru else "Расліны і грыбы",
                "subtitle": "Флора и микобиота" if is_ru else "Флора і мікабіёта",
                "description": "Дикорастущие лесные орхидеи, первоцветы, реликтовые деревья и грибы." if is_ru else "Дзікарослыя архідэі, першацветы, рэліктавыя дрэвы і грыбы.",
                "icon": "LOCAL_FLORIST",
                "badge": "Флора и грибы" if is_ru else "Флора і грыбы"
            },
            {
                "id": "tracks",
                "title": "Следопыт и биотопы" if is_ru else "Следапыт і біятопы",
                "subtitle": "Полевые признаки" if is_ru else "Палявыя прыкметы",
                "description": "Отпечатки лап и копыт, формы нор, погрызы, жилища и лесные биотопы." if is_ru else "Адбіткі лап і капытоў, формы нор, жыллё і лясныя біятопы.",
                "icon": "EXPLORE",
                "badge": "Следы и биотопы" if is_ru else "Сляды і биотопы"
            },
            {
                "id": "law",
                "title": "Охрана и законы" if is_ru else "Ахова і законы",
                "subtitle": "Заповедное дело" if is_ru else "Запаведная справа",
                "description": "Охранные категории I–IV, заповедники Беларуси и ответственность по ст. 16.8 КоАП." if is_ru else "Ахоўныя катэгорыі I–IV, запаведнікі Беларусі і арт. 16.8 КаАП.",
                "icon": "SHIELD",
                "badge": "Законы и категории" if is_ru else "Законы і катэгорыі"
            }
        ]

    @staticmethod
    def _first_sentence(text: str, max_len: int = 180) -> str:
        if not text:
            return ""
        clean = " ".join(text.strip().split())
        if len(clean) <= max_len:
            return clean
        dot_idx = clean.find(".", 40, max_len)
        if dot_idx != -1:
            return clean[:dot_idx + 1]
        return clean[:max_len].rstrip(" ,;:") + "..."

    @staticmethod
    def _mask_species_name(text: str, sp: Dict[str, Any], replacement: str = "данный вид") -> str:
        """Скрывает прямое упоминание названия вида и латыни в тексте подсказки для игры-детектива."""
        if not text:
            return ""
        result = text
        candidates = [
            sp.get("name_ru", ""),
            sp.get("name_be", ""),
            sp.get("name_lat", ""),
        ]
        # Также маскируем отдельные длинные слова видового названия и родовое латинское слово
        for full_name in list(candidates):
            for part in full_name.split():
                if len(part) >= 5:
                    candidates.append(part)
        for token in sorted({c.strip() for c in candidates if c and len(c.strip()) >= 4}, key=len, reverse=True):
            result = re.sub(re.escape(token), replacement, result, flags=re.IGNORECASE)
        return result

    @staticmethod
    def _photo_prompt_for_species(sp: Dict[str, Any]) -> tuple[str, str]:
        group = sp.get("taxon_group", "")
        kingdom = sp.get("kingdom", "animals")
        if group == "birds":
            return (
                "Какая редкая птица из Красной книги Беларуси изображена на фотографии?",
                "Якая рэдкая птушка з Чырвонай кнігі Беларусі выяўлена на фатаграфіі?"
            )
        if group == "insects":
            return (
                "Какое редкое насекомое из Красной книги Беларуси изображено на фотографии?",
                "Якое рэдкае насякомае з Чырвонай кнігі Беларусі выяўлена на фатаграфіі?"
            )
        if group == "fish":
            return (
                "Какая редкая рыба из Красной книги Беларуси изображена на фотографии?",
                "Якая рэдкая рыба з Чырвонай кнігі Беларусі выяўлена на фатаграфіі?"
            )
        if group == "mushrooms":
            return (
                "Какой редкий гриб из Красной книги Беларуси изображен на фотографии?",
                "Які рэдкі грыб з Чырвонай кнігі Беларусі выяўлены на фатаграфіі?"
            )
        if kingdom == "plants":
            return (
                "Какое редкое растение из Красной книги Беларуси изображено на фотографии?",
                "Якая рэдкая расліна з Чырвонай кнігі Беларусі выяўлена на фатаграфіі?"
            )
        return (
            "Какое редкое животное из Красной книги Беларуси изображено на фотографии?",
            "Якая рэдкая жывёла з Чырвонай кнігі Беларусі выяўлена на фатаграфіі?"
        )

    def _get_valid_photo_species(self) -> List[Dict[str, Any]]:
        if self._valid_photo_species_cache is not None:
            return self._valid_photo_species_cache
        with self._cache_lock:
            if self._valid_photo_species_cache is None:
                all_species = db_manager.get_species()
                assets_root = get_assets_dir()
                self._valid_photo_species_cache = [
                    s for s in all_species
                    if s.get("image_url")
                    and os.path.exists(os.path.join(assets_root, s["image_url"].lstrip("/")))
                ]
            return self._valid_photo_species_cache

    def _get_common_species_with_photos(self) -> List[Dict[str, Any]]:
        if self._common_species_cache is not None:
            return self._common_species_cache
        with self._cache_lock:
            if self._common_species_cache is None:
                assets_root = get_assets_dir()
                cat_path = os.path.join(assets_root, "ai", "common_species", "catalog.json")
                items: List[Dict[str, Any]] = []
                if os.path.exists(cat_path):
                    try:
                        with open(cat_path, "r", encoding="utf-8") as f:
                            raw_list = json.load(f)
                        for entry in raw_list:
                            cid = entry.get("id", "")
                            c_dir = os.path.join(assets_root, "ai", "common_species", cid)
                            photos = []
                            if os.path.isdir(c_dir):
                                photos = [
                                    f"/ai/common_species/{cid}/{fn}"
                                    for fn in sorted(os.listdir(c_dir))
                                    if fn.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))
                                ]
                            item_copy = dict(entry)
                            item_copy["photos"] = photos
                            items.append(item_copy)
                    except Exception:
                        items = []
                self._common_species_cache = items
            return self._common_species_cache

    # =========================================================================
    # ИГРА 1: «КРАСНАЯ КНИГА ИЛИ ОБЫЧНЫЙ ВИД?» (БЛИЦ-СОРТИРОВКА)
    # =========================================================================
    def build_blitz_rounds(self, count: int = 10) -> List[Dict[str, Any]]:
        valid_rb = [
            s for s in self._get_valid_photo_species()
            if s.get("taxon_group") in RECOGNIZABLE_PHOTO_GROUPS
        ]
        if len(valid_rb) < count:
            valid_rb = list(self._get_valid_photo_species())

        common_pool = [c for c in self._get_common_species_with_photos() if c.get("photos")]
        common_quota = min(len(common_pool), count // 2)
        rb_quota = max(0, count - common_quota)

        featured_rb = [s for s in valid_rb if s.get("is_featured")]
        regular_rb = [s for s in valid_rb if not s.get("is_featured")]
        random.shuffle(featured_rb)
        random.shuffle(regular_rb)
        chosen_rb = (featured_rb[: max(1, rb_quota // 2)] + regular_rb)[:rb_quota]
        if len(chosen_rb) < rb_quota:
            used = {s["id"] for s in chosen_rb}
            chosen_rb.extend([s for s in valid_rb if s["id"] not in used][: rb_quota - len(chosen_rb)])

        chosen_common = random.sample(common_pool, common_quota) if common_quota > 0 else []

        rounds: List[Dict[str, Any]] = []
        for sp in chosen_rb:
            short_ru = self._first_sentence(sp.get("description_ru", ""), 170)
            short_be = self._first_sentence(sp.get("description_be", ""), 170) or short_ru
            rounds.append({
                "is_redbook": True,
                "name_ru": sp["name_ru"],
                "name_be": sp["name_be"],
                "name_lat": sp["name_lat"],
                "category": sp["category"],
                "image_url": sp["image_url"],
                "related_species_id": sp["id"],
                "explanation_ru": (
                    f"{sp['name_ru']} ({sp['name_lat']}) включён в Красную книгу Республики Беларусь "
                    f"({sp['category']} категория охраны). {short_ru}"
                ).strip(),
                "explanation_be": (
                    f"{sp['name_be']} ({sp['name_lat']}) занесены ў Чырвоную кнігу Рэспублікі Беларусь "
                    f"({sp['category']} катэгорыя аховы). {short_be}"
                ).strip(),
            })

        for cm in chosen_common:
            img_url = random.choice(cm["photos"])
            rounds.append({
                "is_redbook": False,
                "name_ru": cm["name_ru"],
                "name_be": cm["name_be"],
                "name_lat": cm["name_lat"],
                "category": None,
                "image_url": img_url,
                "related_species_id": None,
                "explanation_ru": f"{cm['name_ru']} ({cm['name_lat']}) — {cm.get('note_ru', 'обычный вид Беларуси, не включённый в Красную книгу.')}",
                "explanation_be": f"{cm['name_be']} ({cm['name_lat']}) — {cm.get('note_be', 'звычайны від Беларусі, не занесены ў Чырвоную кнігу.')}",
            })

        random.shuffle(rounds)
        for idx, item in enumerate(rounds, start=1):
            item["id"] = idx
        return rounds

    # =========================================================================
    # ИГРА 2: «ЭКОЛОГИЧЕСКИЕ ПАРЫ: ВИД И БИОТОП»
    # =========================================================================
    def build_eco_pairs_rounds(self, rounds_count: int = 3) -> List[Dict[str, Any]]:
        valid_species = self._get_valid_photo_species()
        by_biotope: Dict[str, List[Dict[str, Any]]] = {
            "forest": [],
            "aquatic": [],
            "wetland": [],
            "meadow": [],
        }
        for sp in valid_species:
            b_key = sp.get("biotope", "forest")
            if b_key in by_biotope:
                by_biotope[b_key].append(sp)

        for b_list in by_biotope.values():
            # Ставим знаковые виды ближе к началу с перемешиванием
            feat = [s for s in b_list if s.get("is_featured")]
            reg = [s for s in b_list if not s.get("is_featured")]
            random.shuffle(feat)
            random.shuffle(reg)
            b_list[:] = feat + reg

        used_ids: set[str] = set()
        rounds: List[Dict[str, Any]] = []

        for r_idx in range(1, rounds_count + 1):
            chosen_for_round: List[tuple[str, Dict[str, Any]]] = []
            for b_key in ("forest", "aquatic", "wetland", "meadow"):
                candidate = next((s for s in by_biotope[b_key] if s["id"] not in used_ids), None)
                if candidate is None and by_biotope[b_key]:
                    candidate = random.choice(by_biotope[b_key])
                if candidate is not None:
                    used_ids.add(candidate["id"])
                    chosen_for_round.append((b_key, candidate))

            if len(chosen_for_round) < 2:
                break

            left_items = []
            right_items = []
            for p_idx, (b_key, sp) in enumerate(chosen_for_round, start=1):
                pair_id = f"r{r_idx}_p{p_idx}"
                b_title_ru, b_title_be = BIOTOPE_LABELS.get(b_key, BIOTOPE_LABELS["forest"])
                parks = sp.get("national_parks") or []
                park_ru = parks[0] if parks else ""
                park_be = PARK_TRANSLATIONS_BE.get(park_ru, park_ru) if park_ru else ""

                be_tr = SPECIES_BE_TRANSLATIONS.get(sp["id"], {})
                hab_ru = self._first_sentence(sp.get("habitat", ""), 115)
                hab_be = self._first_sentence(be_tr.get("habitat", sp.get("habitat", "")), 115)

                if park_ru:
                    desc_ru = f"{hab_ru} (ООПТ: {park_ru})"
                    desc_be = f"{hab_be} (ААПТ: {park_be})"
                else:
                    desc_ru = hab_ru
                    desc_be = hab_be

                left_items.append({
                    "pair_id": pair_id,
                    "species_id": sp["id"],
                    "name_ru": sp["name_ru"],
                    "name_be": sp["name_be"],
                    "name_lat": sp["name_lat"],
                    "category": sp["category"],
                    "image_url": sp["image_url"],
                })
                right_items.append({
                    "pair_id": pair_id,
                    "biotope": b_key,
                    "title_ru": b_title_ru,
                    "title_be": b_title_be,
                    "desc_ru": desc_ru,
                    "desc_be": desc_be,
                })

            random.shuffle(left_items)
            random.shuffle(right_items)
            # Гарантируем настоящее перемешивание (derangement): ни одна пара 1-А, 2-Б не стоит напротив себя
            if len(left_items) > 1:
                for _ in range(25):
                    if not any(l["pair_id"] == r["pair_id"] for l, r in zip(left_items, right_items)):
                        break
                    random.shuffle(right_items)
            rounds.append({
                "round_index": r_idx,
                "left_items": left_items,
                "right_items": right_items,
            })

        return rounds

    # =========================================================================
    # ИГРА 3: «ПОЛЕВОЙ ДЕТЕКТИВ: УЗНАЙ ВИД ПО 3 УЛИКАМ»
    # =========================================================================
    def build_detective_cases(self, count: int = 5) -> List[Dict[str, Any]]:
        valid_species = self._get_valid_photo_species()
        pool = [s for s in valid_species if s.get("taxon_group") in RECOGNIZABLE_PHOTO_GROUPS]
        if len(pool) < count:
            pool = valid_species

        by_group: Dict[str, List[Dict[str, Any]]] = {}
        for s in valid_species:
            by_group.setdefault(s.get("taxon_group", "other"), []).append(s)

        featured = [s for s in pool if s.get("is_featured")]
        regular = [s for s in pool if not s.get("is_featured")]
        random.shuffle(featured)
        random.shuffle(regular)
        targets = (featured[: max(2, (count + 1) // 2)] + regular)[:count]
        random.shuffle(targets)

        cases: List[Dict[str, Any]] = []
        for idx, sp in enumerate(targets, start=1):
            same_group = [
                c for c in by_group.get(sp.get("taxon_group", "other"), [])
                if c["id"] != sp["id"] and c["name_ru"] != sp["name_ru"]
            ]
            if len(same_group) < 3:
                same_group.extend([
                    c for c in valid_species
                    if c["id"] != sp["id"] and c["id"] not in {g["id"] for g in same_group}
                ])
            if len(same_group) < 3:
                continue

            distractors = random.sample(same_group, 3)

            t_names = TAXON_TRANSLATIONS.get(sp.get("taxon_group", ""), {})
            taxon_ru = t_names.get("ru", "Редкий вид")
            taxon_be = t_names.get("be", "Рэдкі від")

            regs_ru = sp.get("distribution_rb") or []
            regs_be = [REGION_TRANSLATIONS_BE.get(r, r) for r in regs_ru]
            reg_str_ru = ", ".join(regs_ru) if regs_ru else "отдельные районы Беларуси"
            reg_str_be = ", ".join(regs_be) if regs_be else "асобныя раёны Беларусі"

            parks_ru = sp.get("national_parks") or []
            parks_be = [PARK_TRANSLATIONS_BE.get(p, p) for p in parks_ru]
            park_part_ru = f" ООПТ: {', '.join(parks_ru[:2])}." if parks_ru else ""
            park_part_be = f" ААПТ: {', '.join(parks_be[:2])}." if parks_be else ""

            months = sorted({m for m in (sp.get("phenology_months") or []) if 1 <= m <= 12})
            if months:
                m_ru = f"{MONTHS_SHORT_RU[months[0]]}–{MONTHS_SHORT_RU[months[-1]]}" if len(months) > 1 else MONTHS_SHORT_RU[months[0]]
                m_be = f"{MONTHS_SHORT_BE[months[0]]}–{MONTHS_SHORT_BE[months[-1]]}" if len(months) > 1 else MONTHS_SHORT_BE[months[0]]
            else:
                m_ru, m_be = "круглый год", "круглы год"

            # Улика 1: Таксон, категория охраны, регионы и сезонность
            clue1_ru = (
                f"Группа: {taxon_ru}. Статус в Красной книге РБ: {sp['category']} категория охраны. "
                f"Ареал по областям: {reg_str_ru}. Активность: {m_ru}.{park_part_ru}"
            )
            clue1_be = (
                f"Група: {taxon_be}. Статус у Чырвонай кнізе РБ: {sp['category']} катэгорыя аховы. "
                f"Арэал па абласцях: {reg_str_be}. Актыўнасць: {m_be}.{park_part_be}"
            )

            # Улика 2: Местообитание и морфология (с маскировкой названия вида)
            be_info = SPECIES_BE_TRANSLATIONS.get(sp["id"], {})
            hab_ru = self._mask_species_name(sp.get("habitat", ""), sp, "искомый вид")
            morph_ru = self._mask_species_name(self._first_sentence(sp.get("morphology", ""), 200), sp, "искомый вид")
            hab_be = self._mask_species_name(be_info.get("habitat", sp.get("habitat", "")), sp, "гэты від")
            morph_be = self._mask_species_name(
                self._first_sentence(be_info.get("morphology", sp.get("morphology", "")), 200),
                sp,
                "гэты від",
            )
            clue2_ru = f"Биотоп: {hab_ru} Признаки: {morph_ru}".strip()
            clue2_be = f"Біятоп: {hab_be} Прыкметы: {morph_be}".strip()

            # Улика 3: Фотодоказательство и отличие от сходных видов
            look_ru = self._mask_species_name(
                self._first_sentence(sp.get("look_alike_species") or "", 180),
                sp,
                "искомый вид",
            )
            look_be = self._mask_species_name(
                self._first_sentence(be_info.get("look_alike_species", sp.get("look_alike_species") or ""), 180),
                sp,
                "гэты від",
            )
            clue3_ru = look_ru or "Открыта полевая фотография вида из архива мониторинга Беларуси."
            clue3_be = look_be or "Адкрыта палявая фатаграфія віду з архіва маніторынгу Беларусі."

            paired = [(sp["name_ru"], sp["name_be"], True)] + [
                (d["name_ru"], d["name_be"], False) for d in distractors
            ]
            random.shuffle(paired)
            corr_idx = next((i for i, p in enumerate(paired) if p[2]), 0)

            short_desc_ru = self._first_sentence(sp.get("description_ru", ""), 180)
            short_desc_be = self._first_sentence(sp.get("description_be", ""), 180) or short_desc_ru

            cases.append({
                "id": idx,
                "related_species_id": sp["id"],
                "name_ru": sp["name_ru"],
                "name_be": sp["name_be"],
                "name_lat": sp["name_lat"],
                "category": sp["category"],
                "image_url": sp["image_url"],
                "clues_ru": [clue1_ru, clue2_ru, clue3_ru],
                "clues_be": [clue1_be, clue2_be, clue3_be],
                "options_ru": [p[0] for p in paired],
                "options_be": [p[1] for p in paired],
                "correct_index": corr_idx,
                "explanation_ru": f"Загаданный вид: {sp['name_ru']} ({sp['name_lat']}), {sp['category']} категория охраны. {short_desc_ru}",
                "explanation_be": f"Загаданы від: {sp['name_be']} ({sp['name_lat']}), {sp['category']} катэгорыя аховы. {short_desc_be}",
            })

        return cases

    def _generate_photo_quizzes(self, count: int = 10) -> List[Dict[str, Any]]:
        valid_species = self._get_valid_photo_species()
        if len(valid_species) < 4:
            return []

        pool = [s for s in valid_species if s.get("taxon_group") in RECOGNIZABLE_PHOTO_GROUPS]
        if len(pool) < count:
            pool = valid_species

        by_group: Dict[str, List[Dict[str, Any]]] = {}
        by_kingdom: Dict[str, List[Dict[str, Any]]] = {}
        for s in valid_species:
            by_group.setdefault(s.get("taxon_group", "other"), []).append(s)
            by_kingdom.setdefault(s.get("kingdom", "animals"), []).append(s)

        featured = [s for s in pool if s.get("is_featured")]
        regular = [s for s in pool if not s.get("is_featured")]
        random.shuffle(featured)
        random.shuffle(regular)

        featured_quota = min(len(featured), max(1, count // 2))
        targets = featured[:featured_quota] + regular[:max(0, count - featured_quota)]
        if len(targets) < count:
            used_ids = {s["id"] for s in targets}
            rest = [s for s in pool if s["id"] not in used_ids]
            random.shuffle(rest)
            targets.extend(rest[:count - len(targets)])
        random.shuffle(targets)

        generated: List[Dict[str, Any]] = []
        for idx, sp in enumerate(targets[:count], start=1):
            group_candidates = [
                c for c in by_group.get(sp.get("taxon_group", "other"), [])
                if c["id"] != sp["id"] and c["name_ru"] != sp["name_ru"]
            ]
            if len(group_candidates) < 3:
                kingdom_candidates = [
                    c for c in by_kingdom.get(sp.get("kingdom", "animals"), [])
                    if c["id"] != sp["id"] and c["name_ru"] != sp["name_ru"]
                    and c["id"] not in {g["id"] for g in group_candidates}
                ]
                random.shuffle(kingdom_candidates)
                group_candidates.extend(kingdom_candidates)

            if len(group_candidates) < 3:
                fallback = [
                    c for c in valid_species
                    if c["id"] != sp["id"] and c["name_ru"] != sp["name_ru"]
                    and c["id"] not in {g["id"] for g in group_candidates}
                ]
                random.shuffle(fallback)
                group_candidates.extend(fallback)

            if len(group_candidates) < 3:
                continue

            distractors = random.sample(group_candidates, 3)
            q_ru, q_be = self._photo_prompt_for_species(sp)

            short_ru = self._first_sentence(sp.get("description_ru", ""))
            short_be = self._first_sentence(sp.get("description_be", "")) or short_ru

            exp_ru = f"На фотографии: {sp['name_ru']} ({sp['name_lat']}), {sp['category']} категория охраны."
            if short_ru:
                exp_ru += f" {short_ru}"

            exp_be = f"На фатаграфіі: {sp['name_be']} ({sp['name_lat']}), {sp['category']} катэгорыя аховы."
            if short_be:
                exp_be += f" {short_be}"

            generated.append({
                "id": -idx,
                "quiz_type": "photo",
                "question_ru": q_ru,
                "question_be": q_be,
                "options_ru": [sp["name_ru"]] + [d["name_ru"] for d in distractors],
                "options_be": [sp["name_be"]] + [d["name_be"] for d in distractors],
                "correct_index": 0,
                "explanation_ru": exp_ru,
                "explanation_be": exp_be,
                "media_url": sp["image_url"],
                "related_species_id": sp["id"],
            })

        return generated

    def _generate_thematic_species_quizzes(self, category_id: str, count: int = 6) -> List[Dict[str, Any]]:
        """
        Генерирует разнообразные динамические вопросы из 515 видов БД
        для разделов animals, plants, tracks и law, чтобы вопросы всегда шли вразнобой.
        """
        all_species = db_manager.get_species()
        if len(all_species) < 4:
            return []

        if category_id == "animals":
            pool = [s for s in all_species if s.get("kingdom") == "animals"]
        elif category_id == "plants":
            pool = [s for s in all_species if s.get("kingdom") in ("plants", "fungi")]
        elif category_id == "tracks":
            pool = [s for s in all_species if s.get("national_parks") or s.get("biotope")]
        else:
            pool = list(all_species)

        if not pool:
            return []

        random.shuffle(pool)
        generated: List[Dict[str, Any]] = []
        cat_labels_ru = {
            "I": "I категория (CR — на грани исчезновения)",
            "II": "II категория (EN — исчезающий вид)",
            "III": "III категория (VU — уязвимый вид)",
            "IV": "IV категория (NT — вид под наблюдением)",
        }
        cat_labels_be = {
            "I": "I катэгорыя (CR — на мяжы знікнення)",
            "II": "II катэгорыя (EN — знікаючы від)",
            "III": "III катэгорыя (VU — уразлівы від)",
            "IV": "IV катэгорыя (NT — від пад назіраннем)",
        }
        all_parks = [
            "Национальный парк «Беловежская пуща»",
            "Национальный парк «Припятский»",
            "Березинский биосферный заповедник",
            "Национальный парк «Нарочанский»",
            "Национальный парк «Браславские озера»",
            "Полесский радиационно-экологический заповедник",
            "Республиканский заказник «Споровский»",
            "Республиканский заказник «Званец»",
        ]

        for idx, sp in enumerate(pool[: count * 2], start=1):
            if len(generated) >= count:
                break

            be_info = SPECIES_BE_TRANSLATIONS.get(sp["id"], {})
            hab_be_raw = be_info.get("habitat") or sp.get("description_be") or sp.get("habitat", "")
            q_kind = idx % 3
            if category_id == "law":
                opts_ru = [cat_labels_ru[k] for k in ("I", "II", "III", "IV")]
                opts_be = [cat_labels_be[k] for k in ("I", "II", "III", "IV")]
                corr_idx = ("I", "II", "III", "IV").index(sp["category"]) if sp["category"] in ("I", "II", "III", "IV") else 3
                q_ru = f"Какая категория национальной охраны присвоена виду «{sp['name_ru']}» ({sp['name_lat']})?"
                q_be = f"Якая катэгорыя нацыянальнай аховы прысвоена віду «{sp['name_be']}» ({sp['name_lat']})?"
                exp_ru = f"{sp['name_ru']} имеет {cat_labels_ru.get(sp['category'], sp['category'])}. {self._first_sentence(sp.get('protection_measures', ''), 160)}"
                exp_be = f"{sp['name_be']} мае {cat_labels_be.get(sp['category'], sp['category'])}."
            elif q_kind == 0:
                # Вопрос про основной биотоп
                b_keys = ["forest", "aquatic", "wetland", "meadow"]
                correct_b = sp.get("biotope", "forest")
                if correct_b not in b_keys:
                    correct_b = "forest"
                opts_ru = [BIOTOPE_LABELS[k][0] for k in b_keys]
                opts_be = [BIOTOPE_LABELS[k][1] for k in b_keys]
                corr_idx = b_keys.index(correct_b)
                q_ru = f"Какая природная экосистема является основным биотопом для вида «{sp['name_ru']}» ({sp['name_lat']})?"
                q_be = f"Якая прыродная экасістэма з'яўляецца асноўным біятопам для віду «{sp['name_be']}» ({sp['name_lat']})?"
                exp_ru = f"Основной биотоп вида {sp['name_ru']}: {self._first_sentence(sp.get('habitat', ''), 170)}"
                exp_be = f"Асноўны біятоп віду {sp['name_be']}: {self._first_sentence(hab_be_raw, 170)}"
            elif q_kind == 1 and sp.get("national_parks"):
                # Вопрос про ООПТ / заповедник
                park_ru = sp["national_parks"][0]
                park_be = PARK_TRANSLATIONS_BE.get(park_ru, park_ru)
                sp_parks_norm = {p.lower() for p in sp["national_parks"]}
                wrong_parks_ru = [
                    p for p in all_parks
                    if p not in sp["national_parks"]
                    and not any(w in p.lower() for w in sp_parks_norm)
                    and p.lower() != park_ru.lower()
                ]
                if len(wrong_parks_ru) < 3:
                    continue
                chosen_wrong = random.sample(wrong_parks_ru, 3)
                opts_ru = [park_ru] + chosen_wrong
                opts_be = [park_be] + [PARK_TRANSLATIONS_BE.get(p, p) for p in chosen_wrong]
                corr_idx = 0
                q_ru = f"На какой особо охраняемой природной территории Беларуси отмечен редкий вид «{sp['name_ru']}»?"
                q_be = f"На якой асабліва ахоўнай прыроднай тэрыторыі Беларусі адзначаны рэдкі від «{sp['name_be']}»?"
                exp_ru = f"{sp['name_ru']} охраняется на территории ООПТ: {', '.join(sp['national_parks'][:3])}."
                exp_be = f"{sp['name_be']} ахоўваецца на тэрыторыі ААПТ: {', '.join([PARK_TRANSLATIONS_BE.get(p, p) for p in sp['national_parks'][:3]])}."
            else:
                # Вопрос про отличие по ареалу / принадлежности к виду Красной книги
                others = [c for c in pool if c["id"] != sp["id"] and c.get("biotope") != sp.get("biotope")]
                if len(others) < 3:
                    others = [c for c in all_species if c["id"] != sp["id"]]
                distractors = random.sample(others, 3)
                opts_ru = [sp["name_ru"]] + [d["name_ru"] for d in distractors]
                opts_be = [sp["name_be"]] + [d["name_be"] for d in distractors]
                corr_idx = 0
                hab_short_ru = self._mask_species_name(self._first_sentence(sp.get("habitat", ""), 140), sp, "этот редкий вид")
                hab_short_be = self._mask_species_name(self._first_sentence(hab_be_raw, 140), sp, "гэты рэдкі від")
                q_ru = f"Какой редкий вид Красной книги Беларуси ({sp['category']} кат.) приурочен к условиям: {hab_short_ru}"
                q_be = f"Які рэдкі від Чырвонай кнігі Беларусі ({sp['category']} кат.) прымеркаваны да ўмоў: {hab_short_be}"
                exp_ru = f"Верный ответ: {sp['name_ru']} ({sp['name_lat']}). {self._first_sentence(sp.get('description_ru', ''), 160)}"
                exp_be = f"Правільны адказ: {sp['name_be']} ({sp['name_lat']}). {self._first_sentence(sp.get('description_be', ''), 160)}"

            generated.append({
                "id": -(1000 + idx),
                "quiz_type": category_id,
                "question_ru": q_ru,
                "question_be": q_be,
                "options_ru": opts_ru,
                "options_be": opts_be,
                "correct_index": corr_idx,
                "explanation_ru": exp_ru,
                "explanation_be": exp_be,
                "media_url": sp.get("image_url"),
                "related_species_id": sp["id"],
            })

        return generated

    def build_quiz_set(self, category_id: str = "tournament", limit: int = 10) -> List[Dict[str, Any]]:
        """Чистая генерация перемешанного набора вопросов без мутации глобального стейта."""
        if category_id == "photo":
            selected = self._generate_photo_quizzes(limit)
        elif category_id == "tournament":
            photo_count = min(3, max(1, limit // 3))
            photo_q = self._generate_photo_quizzes(photo_count)
            dyn_extra = self._generate_thematic_species_quizzes("tracks", 3) + self._generate_thematic_species_quizzes("law", 2)
            text_q = list(db_manager.get_quizzes()) + dyn_extra
            random.shuffle(text_q)
            selected = photo_q + text_q[:max(0, limit - len(photo_q))]
            random.shuffle(selected)
        else:
            static_q = list(db_manager.get_quizzes(category_id))
            dyn_q = self._generate_thematic_species_quizzes(category_id, count=max(6, limit))
            random.shuffle(static_q)
            random.shuffle(dyn_q)
            # Смешиваем авторские и динамические вопросы вразнобой
            static_quota = min(len(static_q), max(4, limit // 2))
            combined = static_q[:static_quota] + dyn_q[: max(0, limit - static_quota)]
            if len(combined) < limit:
                used_ids = {q["id"] for q in combined}
                rest = [q for q in (static_q + dyn_q) if q["id"] not in used_ids]
                random.shuffle(rest)
                combined.extend(rest[: limit - len(combined)])
            random.shuffle(combined)
            selected = combined[:limit]

        session_list = []
        for q in selected:
            q_copy = dict(q)
            opts_ru = list(q["options_ru"])
            opts_be = list(q["options_be"])
            corr_idx = q["correct_index"]

            paired = []
            for i in range(len(opts_ru)):
                ru_val = opts_ru[i]
                be_val = opts_be[i] if i < len(opts_be) else ru_val
                paired.append((ru_val, be_val, (i == corr_idx)))

            random.shuffle(paired)
            q_copy["options_ru"] = [p[0] for p in paired]
            q_copy["options_be"] = [p[1] for p in paired]
            q_copy["correct_index"] = next((i for i, p in enumerate(paired) if p[2]), 0)
            session_list.append(q_copy)

        return session_list

    def start_session(self, category_id: str = "tournament", limit: int = 10) -> List[Dict[str, Any]]:
        return self._default_session.start(category_id=category_id, limit=limit)

    def get_all_quizzes(self, quiz_type: Optional[str] = None) -> List[Dict[str, Any]]:
        return db_manager.get_quizzes(quiz_type)

    def check_answer(self, quiz_id: int, selected_index: int, language: str = "ru") -> Dict[str, Any]:
        return self._default_session.check_answer(quiz_id=quiz_id, selected_index=selected_index, language=language)

    def reset_score(self) -> None:
        self._default_session.reset_score()

    def get_certificate_data(self, user_name: str, total_count: Optional[int] = None, language: str = "ru") -> Dict[str, Any]:
        return self._default_session.get_certificate_data(user_name=user_name, total_count=total_count, language=language)


quiz_service = QuizService()
