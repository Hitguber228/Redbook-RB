"""
Ленивая загрузка эталонного реестра видов Красной книги Республики Беларусь
(Постановление Минприроды РБ № 10 от 14 марта 2025 года) и банка викторин.

Файлы JSON читаются с диска ТОЛЬКО при первичной инициализации пустой БД,
не занимая оперативную память при обычном запуске приложения с готовой redbook.db.
"""

import json
import os
from typing import Any, Dict, List

_SPECIES_JSON_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "scripts", "full_redbook_species.json")
)
_QUIZZES_JSON_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "quizzes_seed.json")
)


def load_initial_species_data() -> List[Dict[str, Any]]:
    """Читает эталонный список 515 видов из JSON при первичном заполнении БД."""
    if os.path.exists(_SPECIES_JSON_PATH):
        with open(_SPECIES_JSON_PATH, encoding="utf-8") as f:
            return json.load(f)
    return []


def load_initial_quizzes_data() -> List[Dict[str, Any]]:
    """Читает стартовый банк вопросов викторин из JSON при первичном заполнении БД."""
    if os.path.exists(_QUIZZES_JSON_PATH):
        with open(_QUIZZES_JSON_PATH, encoding="utf-8") as f:
            return json.load(f)
    return []


def __getattr__(name: str) -> Any:
    if name == "INITIAL_SPECIES_DATA":
        return load_initial_species_data()
    if name == "INITIAL_QUIZZES_DATA":
        return load_initial_quizzes_data()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
