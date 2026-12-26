# Архитектура, инженерные решения и оптимизация

Документ описывает внутреннее устройство программного комплекса «Интерактивная Красная книга Республики Беларусь», обоснование выбора технологий и конкретные оптимизации производительности, памяти, безопасности и качества.

Вернуться к обзору: [README.md](../README.md) · Описание функций: [docs/FEATURES.md](FEATURES.md)

---

## 1. Высокоуровневая архитектура

Приложение построено по слоистой архитектуре **Offline-First** на единой кодовой базе Python (`~14 273` строк в `src/`):

```mermaid
flowchart TB
  subgraph UI["Слой интерфейса (Flet 1.1.2 / Flutter Material 3)"]
    Shell["RedBookApp Shell\n(SafeArea, NavigationBar, Back Stack, RU/BE, Light/Dark)"]
    Base["BaseViewMixin + ScrollPreservingMixin"]
    Views["6 вкладок + SpeciesDetailView + EmbeddedMapView"]
  end

  subgraph Services["Слой сервисов (чистый Python без зависимости от UI)"]
    AI["AIService\n(MobileNetV3-Large ONNX + OOD)"]
    Quiz["QuizService / QuizSession\n(56 базовых + динамические игры)"]
    Pheno["PhenologyService\n(12 месяцев, события и роли)"]
    HTTP["LocalAssetServer\n(HTTP/1.1 Keep-Alive, 127.0.0.1)"]
  end

  subgraph Data["Слой данных и ресурсов"]
    Domain["domain_constants.py\n(нормализация RU/BE/LAT, области, 20 ООПТ)"]
    DB["DatabaseManager\n(SQLite WAL + In-Memory Cache)"]
    Assets["assets/\n(515 фото, шрифты, species_index.npz, map/index.html)"]
    Map["Leaflet.js GIS WebView\n(GeoJSON оффлайн + спутник/топо онлайн)"]
  end

  Shell --> Base --> Views
  Views --> AI
  Views --> Quiz
  Views --> Pheno
  Views --> DB
  Views --> HTTP
  HTTP --> Assets
  HTTP --> Map
  AI --> DB
  AI --> Assets
  Quiz --> DB
  Pheno --> Domain
  DB --> Domain
```

### Ключевые модули

| Модуль | Назначение |
| --- | --- |
| `main.py`, `run.py` | Точки входа для упакованных сборок (`flet pack` / `flet build apk`) и разработки (`--web` / desktop). |
| `src/main.py` | Корневая оболочка `RedBookApp`: ленивое создание вкладок с кэшированием, `SafeArea`, переключение тем/языков, синхронизация закладок, перехват Android Back (`on_confirm_pop`) и `Escape`. |
| `src/ui/base_view.py` | Единый базовый миксин: токены темы, адаптивные брейкпоинты (`xs/sm/md/lg`), автосинхронизация ширины в `did_mount()`, кроссплатформенный `pick_image_cross_platform`. |
| `src/ui/theme.py` | Дизайн-система v2.1 (`LIGHT_TOKENS`, `DARK_TOKENS`, `Fonts`, `Radius`, стили категорий I–IV и контрастные `on_solid`). |
| `src/domain_constants.py` | Единый источник истины для `normalize_search_text`, областей, 20 ООПТ, 12 таксонов и биотопов. |
| `src/database/db.py` | Потокобезопасный `DatabaseManager` поверх SQLite `WAL` с кэшем видов в памяти и атомарной инвалидацией. |
| `src/database/seed_data.py` | Ленивая загрузка `scripts/full_redbook_species.json` и `src/database/quizzes_seed.json` только при пустой БД. |
| `src/services/ai_service.py` | Локальный инференс `MobileNetV3-Large` (ONNX Runtime), гибридное ранжирование (фото + текст + регион + месяц), OOD-отсечение и кэш эмбеддингов. |
| `src/services/local_asset_server.py` | Встроенный `HTTP/1.1` сервер на `127.0.0.1` для отдачи карты и изображений в WebView/браузер. |
| `src/services/desktop_map_host.py` | Встроенный Edge WebView2 хост (`pywebview` на `.NET STA`-потоке) для открытия ГИС-карты внутри окна Windows EXE с DPI-синхронизацией и живым обновлением состояния. |
| `src/utils.py` | Кроссплатформенное разрешение путей (dev / Android APK / PyInstaller frozen EXE), миграция БД, LRU-кэш миниатюр, безопасный `UrlLauncher`. |

---

## 2. Инженерный выбор стека и компромиссы

| Задача | Выбранное решение | Почему не альтернативы |
| --- | --- | --- |
| UI-фреймворк | **Flet 1.1.2 (Flutter)** | **Tkinter / PyQt** — устаревший UX и отсутствие сборки под Android. **Electron** — лишний Chromium (+500 МБ ОЗУ). Flet даёт единый Python-код, Material 3, плавный рендер и нативный APK/EXE. |
| СУБД | **SQLite 3 (WAL)** | **PostgreSQL / MySQL** требуют серверной установки и настройки прав, что неприменимо для школьных ПК и смартфонов. Вся база из 515 видов — один файл `redbook.db` (~2.2 МБ). |
| ИИ-модуль | **MobileNetV3-Large (ONNX, ~21 МБ) + векторный индекс** | **Облачные API** не работают без интернета и нарушают приватность фото. **Локальные LLM (1.5–3B)** требуют >2 ГБ ОЗУ и неприемлемо нагружают телефоны учащихся. ONNX-векторизатор работает на CPU за доли секунды. |
| Картография | **Leaflet.js + встроенный GeoJSON + тайлы** | Полная интерактивность, лёгкий вес и бесшовный откат в локальный векторный режим при потере связи. |
| Сборка Windows | **PyInstaller `--onefile` (`flet pack`)** | Один переносимый `RedBookBelarus.exe` без установки Python. Компромисс — размер ~230.9 МБ и первый холодный старт ~10–14 с на распаковку в `_MEIPASS`. |
| Сборка Android | **Flet / Flutter `--split-per-abi`** | Раздельные APK для `arm64-v8a` (телефоны, ~160 МБ) и `x86_64` (эмуляторы, ~172 МБ) вместо единого жирного universal APK. |

---

## 3. Оптимизации по слоям

### База данных и старт приложения
- **Ленивая загрузка сидера (`seed_data.py`):** при уже заполненной `redbook.db` (штатный запуск) тяжёлые JSON-файлы не загружаются в память (**экономия ~6.7 МБ пиковой RAM и ~500 мс старта**).
- **In-memory кэш видов (`DatabaseManager`):** справочные запросы `get_species`, `get_species_by_id` и `get_catalog_counts` обслуживаются из предрассчитанного потокобезопасного кэша с преднормализованными строками поиска и распарсенными координатами (**фильтрация ускорена с ~48 мс до <0.2 мс**).
- **SQLite PRAGMA & индексы:** контекстный менеджер `_connection()` всегда закрывает соединение и выставляет `journal_mode=WAL`, `synchronous=NORMAL`, `busy_timeout=5000`; добавлены индексы `idx_quizzes_type` и `idx_observations_species`.
- **Безопасная миграция пользовательской БД (`resolve_writable_db_path`):** при обновлении APK/EXE эталонная БД сравнивается по SHA-1 отпечатку; пользовательские таблицы `observations` и `bookmarks` переносятся через `ATTACH DATABASE` по **пересечению колонок** (`PRAGMA table_info`) с атомарной заменой `os.replace(...)`.

### Нейросеть и локальный HTTP-сервер
- **Ограничение потоков ONNX Runtime:** `ort.SessionOptions` настроен на `intra_op_num_threads=2, inter_op_num_threads=1` — стабильная работа на мобильных CPU без перегрева и конкуренции с UI-потоком.
- **Одноразовая распаковка векторного индекса:** `species_index.npz` читается один раз в словарь массивов NumPy с немедленным закрытием ZIP-дескриптора (**экономия ~57 мс дискового распаковывания на каждое распознавание**).
- **Кэш эмбеддинга последнего снимка:** ключ `(abs_path, mtime_ns) -> query_vec` позволяет мгновенно (`<1 мс`) пересчитывать кандидатов при смене фильтров области, таксона или месяца без повторного прогона нейросети.
- **Потокобезопасность:** ленивые синглтоны `AIService` и `QuizService` защищены `threading.Lock()`.
- **HTTP/1.1 Keep-Alive:** `LocalAssetServer` отдаёт карту, скрипты и фото с `Cache-Control: public, max-age=3600`, снижая число повторных соединений в WebView, и возвращает `403` на попытки листинга директорий.

### Интерфейс, плавность и мобильный UX
- **Event-loop безопасность Flet 1.1.2:** фоновые `threading.Timer` / `threading.Thread` заменены на `page.run_task(...)` с `asyncio.sleep` / `asyncio.to_thread(...)` и отменой устаревших задач в `will_unmount()`.
- **Минимизация перерисовок:**
  - точечное обновление кнопки закладки в `SpeciesDetailView` (без сброса прокрутки);
  - точечная подсветка вариантов ответа и кнопки отправки в `QuizView` (без мигания `AnimatedSwitcher`);
  - точечное обновление списка подсказок автодополнения в `DiaryView`;
  - кэш сигнатуры заголовка `_header_signature` в `RedBookApp`;
  - append-only дозагрузка карточек в `CatalogView` и `CalendarView`.
- **Оптимизация изображений и памяти:**
  - задан `cache_width` на всех карточках, превью и экранах викторин/дневника, чтобы Flutter не декодировал полноразмерные снимки в маленькие контейнеры;
  - добавлен LRU-кэш сжатых миниатюр `load_thumbnail_src(maxsize=96)` в `src/utils.py`;
  - превью загруженного снимка в `AIScannerView` сжимается до `640px` JPEG;
  - очищено **~12.8 МБ** неиспользуемых файлов и старых SVG/GeoJSON-карт; `scripts/` и `assets/ai/field_photos` исключены из сборок через `pyproject.toml`.

### Изоляция пользовательского хранилища (Windows EXE / Android APK)
- В режиме PyInstaller `--onefile` (`sys.frozen == True`) ресурсы читаются из временного каталога `sys._MEIPASS`, а пользовательская база `redbook.db`, CSV-отчёты и фотографии наблюдений всегда сохраняются в постоянной директории `%LOCALAPPDATA%\RedBookBelarus`.
- На Android APK запись идёт в `FLET_APP_STORAGE_DATA`, а выбор фото через `ft.FilePicker` использует прямой локальный `file_item.path` без лишнего копирования байтов в память.

---

## 4. Безопасность и контроль качества

- **CSV formula injection guard:** в `DiaryView.build_csv_bytes()` текстовые ячейки, начинающиеся с `=`, `+`, `-`, `@`, `\t`, `\r`, экранируются ведущим апострофом `'`. Числовые GPS-координаты не искажаются.
- **Нормализация и целостность данных:** исправлено смешение латинской `'i'` и кириллической `'і'` в 87 белорусских записях; проверено тестами отсутствие битых ссылок на фото, дубликатов изображений, пустых координат и пустых белорусских описаний по всем 515 видам.
- **Изоляция автотестов:** `tests/test_utils.py` и `tests/test_app_navigation.py` подменяют БД и `FLET_APP_STORAGE_DATA` на `tmp_path`, не загрязняя рабочую `redbook.db`.
- **Автоматический контроль дизайн-системы:** `test_v21_design_system_compliance_in_views` сканирует `src/ui/views/*.py`, `src/main.py`, `src/ui/base_view.py` и `run.py` на отсутствие запрещённых классов (`ft.Card(`, `AppColors.`, `SURFACE_CONTAINER_`) и эмодзи.
- **Оптимизация ГИС-карты (`assets/map/index.html`):** 1 277 меток видов переведены с DOM-элементов на единый `L.canvas` рендерер с сохранением внешнего вида; попап и выпадающий список видов создаются лениво (батчами по 60 элементов, debounce поиска 80 мс); ползунок радиуса использует debounce 60 мс и `DocumentFragment` без лишних запросов Nominatim; добавлены `updateWhenZooming: false` и `keepBuffer: 2` для тайлов.
- **CI (GitHub Actions):** на каждый push и PR автоматически выполняются `python -m pytest -v` (`68 passed`) и синтаксическая проверка встроенного JavaScript ГИС-карты (`node --check`).

---

## 5. Как перегенерировать или обновить данные

Скрипты подготовки данных находятся в `scripts/` и не входят в релизные бинарники:

- `scripts/sync_map_data.py` — синхронизирует `assets/map/map_data.js` с `redbook.db`.
- `scripts/calibrate_phenology.py` — пересчитывает `phenology_months` по таксономическим и экологическим правилам.
- `scripts/build_field_index.py` — пересобирает мультипрототипный индекс `assets/ai/species_index.npz` с учётом полевых и фоновых видов.
- `scripts/enrich_species_descriptions.py` — нормализация и обогащение текстовых карточек.
