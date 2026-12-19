# Полное Техническое Задание (ТЗ): Этапы P1 и P2

Весь архитектурный фундамент **P0 уже реализован и протестирован (`34 passed`)**:
- зависимости `numpy` и `onnxruntime` добавлены в `requirements.txt`;
- кроссплатформенные пути (`FLET_APP_STORAGE_DATA` / `TEMP`, автокопирование `redbook.db`, защита от серверного `tkinter`/`ImageGrab` в `--web`) вынесены в `src/utils.py`;
- мультипользовательские сессии викторины изолированы в классе `QuizSession` (`src/services/quiz_service.py`);
- кэширование всех 5 вкладок при навигации, смене темы и языка внедрено в `src/main.py`;
- монотонная калибровка уверенности и OOD-фильтр добавлены в `src/services/ai_service.py`;
- честные координаты GPS/пресеты заповедников, прикрепление фото, удаление записей и экспорт CSV реализованы в `src/ui/views/diary_view.py`.

---

## Жёсткие правила среды и дизайн-системы v2.1 (обязательно соблюдать!)

В окружении установлен **Flet `1.1.2`** на **Python `3.14`**. Нарушение этих правил приведёт к `TypeError` или `AttributeError`:
1. **Кнопки Flet 1.1:** у `ft.FilledButton`, `ft.OutlinedButton`, `ft.TextButton` **НЕТ аргумента `text=...`** — всегда передавать `content=ft.Text("...")`.
2. **Геометрия и выравнивание:** использовать `ft.Alignment.CENTER` (в верхнем регистре, не `ft.alignment.center`), `ft.Padding.symmetric(...)` / `ft.Padding.only(...)`, `ft.Border.all(width, color)`.
3. **Изображения:** у `ft.Image` **НЕТ `src_base64`** — только `src=...` (принимает путь `/images/...`, `data:image/...` или `bytes` через `load_image_src()`).
4. **Никаких Material-оттенков и эмодзи:** запрещено использовать `ft.Colors.AMBER_100`, `GREEN_950`, `RED_600`, `SURFACE_CONTAINER_*`, `ft.Card(elevation=...)` и любые эмодзи в UI. Брать цвета строго из `tokens = get_tokens(is_dark)` в `src/ui/theme.py`.
5. **Обновление UI:** внутри экранов всегда вызывать `self._safe_update()`, а не голый `self.update()`.

---

## Блок P1 — Высокоприоритетная доводка UI v2.1, Карты, Данных и Аудио

### Задача P1.1. Довести `AIScannerView` до 100% соответствия Design System v2.1 и BE-локализации
**Файлы:** `src/ui/views/ai_scanner_view.py`, `src/services/ai_service.py`

1. **Статусный баннер (`ai_scanner_view.py:314-345`):**
   - Заменить `ft.Colors.GREEN_50 / AMBER_50 / RED_50` и `GREEN_900 / AMBER_900 / RED_900` на токены `v2.1`:
     - `success`: фон `tokens["primary_container"]`, рамка `tokens["primary"]`, текст `tokens["text_primary"]`;
     - `warning`: фон `tokens["warn_bg"]`, рамка `tokens["warn_border"]`, текст `tokens["warn_text"]`;
     - `error`: фон `ft.Colors.with_opacity(0.14, tokens["accent_crimson"])`, рамка `tokens["accent_crimson"]`, текст `tokens["text_primary"]`.
2. **Карточка загруженного фото (`ai_scanner_view.py:350-498`):**
   - Заменить `ft.Card(elevation=2, ...)` на плоский `ft.Container(padding=20, border_radius=Radius.CARD, bgcolor=tokens["surface_card"], border=get_card_border(is_dark))`.
   - В чипах таксонов (`taxon_chips`) заменить `AppColors.PRIMARY` / `SURFACE_CONTAINER_HIGHEST` на `tokens["primary"]` (`tokens["on_primary"]`) для активного чипа и `tokens["surface_elevated"]` + `tokens["border_subtle"]` (`tokens["text_primary"]`) для неактивного, `border_radius=Radius.CHIP`.
   - Поле `self.refine_field`: `fill_color=tokens["input_fill"]`, `border_color=tokens["input_border"]`, `focused_border_color=tokens["primary"]`, `border_radius=Radius.INPUT`.
3. **Карточки кандидатов и блок результата (`ai_scanner_view.py:603-835`):**
   - В `_create_candidate_card`: убрать `BoxShadow`, заменить `SURFACE_CONTAINER_HIGHEST` на `tokens["surface_elevated"]` / `tokens["surface_card"]`, `border_radius=Radius.CARD`; бейдж категории через `get_category_color(cand.get("category", "IV"), is_dark)` с контрастным текстом (`"#0F1613"` в Dark, `ft.Colors.WHITE` в Light); полоса `ProgressBar` через `tokens["conf_high"]` / `conf_mid` / `conf_low`.
   - Убрать обе обёртки `ft.Card(elevation=3, ...)` в ветках `if is_uncertain:` и `else:` — заменить на плоский `ft.Container` (`surface_card`, `get_card_border(is_dark)`, `Radius.CARD`).
   - Для плашки `is_uncertain` / `is_ood`: использовать `tokens["warn_bg"]`, левую полосу `4px tokens["warn_border"]` и текст `tokens["warn_text"]`.
   - **Исправить баг белорусского языка (`ai_scanner_view.py:782`):** заменить `res.get('name_ru', '')` на `res.get('name_be' if lang == 'be' else 'name_ru', '')`.
   - Добавить параметр `language: str = "ru"` в `AIService.identify_species` / `identify_by_image`, чтобы `status_title`, `warning` и `distinguishing_features` возвращались по-белорусски при `language == "be"`.

### Задача P1.2. Завершить перевод панели фильтров и счётчиков `CatalogView` на v2.1
**Файлы:** `src/ui/views/catalog_view.py`, `src/database/db.py`

1. В `audio_chip`, `filter_panel`, `active_tags_row` и `_create_active_tag` (`catalog_view.py:431-612`): убрать `AppColors.PRIMARY`, `AppColors.PRIMARY_CONTAINER`, `SURFACE_CONTAINER_LOW`, `OUTLINE_VARIANT`, `RED_600` — перевести строго на `tokens[...]`, `get_card_border(is_dark)`, `Radius.CARD` и `Radius.CHIP`.
2. Добавить в `DatabaseManager` метод `get_catalog_counts() -> Dict[str, Any]` и подставлять реальные числа из SQLite вместо захардкоженных `(515)`, `(213)`, `(119)`, `(393)`.

### Задача P1.3. Тёмная тема, двуязычие (RU/BE) и честный радиус ГИС-карты
**Файлы:** `src/ui/views/map_view.py`, `assets/map/index.html`, `src/ui/views/species_detail_view.py`

1. В `map_view.py:226` убрать скрытый множитель `* 2.5`: оставить честное `if min_dist <= self.selected_radius_km:` (пресеты радиусов сделать `[10, 25, 50, 100]` км, дефолт `25` км).
2. При открытии карты передавать `/map/index.html?theme=dark&lang=be` (и `&species=<id>` при переходе из паспорта вида).
3. В `assets/map/index.html`:
   - вынести палитру в CSS-переменные `:root` и `body[data-theme="dark"]` (включая цвета полигонов `belarus_borders.js`: `map_outside`, `map_land`, `map_oblast_line`, `map_state_line`);
   - поддержать `?theme=dark`, `?lang=be` (`sp.name_be` + перевод UI-надписей карты) и `?species=<id>` (автофокус и открытие модального паспорта нужного вида) + кнопку переключения темы в шапке карты;
   - обернуть `fetch("https://nominatim.openstreetmap.org/reverse...")` в `AbortController` с таймаутом `2500 мс`.

### Задача P1.4. Автосинхронизация `redbook.db` → `assets/map/map_data.js`
**Файлы:** `scripts/sync_map_data.py`, `tests/test_database.py`

1. Создать скрипт `scripts/sync_map_data.py`, генерирующий `assets/map/map_data.js` напрямую из `redbook.db`.
2. Прогнать скрипт и добавить автотест `test_map_data_js_synced_with_sqlite()` в `tests/test_database.py`.

### Задача P1.5. Локальные офлайн-аудиозаписи голосов природы
**Файлы:** `assets/audio/`, `src/ui/views/species_detail_view.py`, `src/ui/views/quiz_view.py`

1. Поместить в `assets/audio/` локальные `.mp3`/`.ogg` файлы голосов для ключевых видов и прописать локальные пути `/audio/<id>.mp3` в `redbook.db`.
2. Добавить воспроизведение звука без интернета в паспорте вида и в категории `voice` раздела Викторин.

---

## Блок P2 — Контент 515 видов, Чистка техдолга и Расширенное тестирование

### Задача P2.1. Обогащение описаний для 497 шаблонных видов
- Создать `scripts/enrich_species_descriptions.py`, заменяющий однотипные шаблонные тексты (`description_ru`, `morphology`, `look_alike_species`) у 497 не-витринных видов на содержательные таксоно-специфичные описания с последующей синхронизацией `redbook.db` и `map_data.js`.

### Задача P2.2. Чистка мёртвого кода и закладки («Избранное»)
1. Удалить неиспользуемый `src/database/models.py`.
2. Оживить таблицу `bookmarks` в `db.py` (`toggle_bookmark`, `get_bookmarked_ids`) и добавить кнопку «В избранное» в `CatalogView` и `SpeciesDetailView` (либо удалить мёртвую таблицу, если закладки не нужны).
3. Удалить неиспользуемый словарь `REGION_COLORS` в `species_detail_view.py`.
4. Убрать эмодзи из `print(...)` в `run.py`, чтобы исключить `UnicodeEncodeError` в консолях Windows `cp1251`/`cp866`.

### Задача P2.3. Расширенный тестовый контур (`pytest`)
- Довести число автотестов до `45+`: проверка отсутствия `ft.Card` / `SURFACE_CONTAINER` / эмодзи в `src/ui/views/`, синхронности `map_data.js` с `redbook.db`, белорусской локализации `AIService` и честного радиуса `MapView`.
