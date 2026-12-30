# Интерактивная Красная книга Республики Беларусь

Кроссплатформенный офлайн-атлас и образовательный комплекс по охраняемым видам Беларуси (редакция 2025, **515 видов**). Работает на Windows, Android и в браузере без обязательного подключения к интернету.

[![CI](https://github.com/Hitguber228/Redbook-RB/actions/workflows/ci.yml/badge.svg)](https://github.com/Hitguber228/Redbook-RB/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Hitguber228/Redbook-RB?label=release)](https://github.com/Hitguber228/Redbook-RB/releases/latest)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Flet](https://img.shields.io/badge/Flet-1.1.2%20(Flutter)-02569B)](https://flet.dev/)
[![SQLite](https://img.shields.io/badge/SQLite-WAL%20Offline-003B57?logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![ONNX Runtime](https://img.shields.io/badge/ONNX-MobileNetV3--Large-005CED)](https://onnxruntime.ai/)
[![License: MIT](https://img.shields.io/badge/License-MIT-1C4234.svg)](LICENSE)

[Функции и экраны](docs/FEATURES.md) · [Архитектура и оптимизация](docs/ARCHITECTURE.md) · [Сборка](packaging/README.md) · [История изменений](CHANGELOG.md) · [Безопасность](SECURITY.md) · [Участие](CONTRIBUTING.md) · [Лицензия MIT](LICENSE)

---

## Скачать готовые версии (`v1.0.2`)

Сборки для **Linux** и **macOS (Apple Silicon)** доступны в **[GitHub Releases → v1.0.2](https://github.com/Hitguber228/Redbook-RB/releases/tag/v1.0.2)** (вместе с общим `SHA256SUMS.txt`). Windows-версия остаётся в релизе **[v1.0.1](https://github.com/Hitguber228/Redbook-RB/releases/tag/v1.0.1)**, Android-версии — в **[v1.0.0](https://github.com/Hitguber228/Redbook-RB/releases/tag/v1.0.0)**.

| Платформа | Файл в Releases | Размер | Назначение |
| --- | --- | --- | --- |
| **Linux (x86_64)** | `RedBookBelarus-linux-x86_64.tar.gz` (`v1.0.2`) | 143.2 МБ | Автономный бандл со встроенной ГИС-картой WebKit2GTK (`libwebkit2gtk-4.1-0`). |
| **macOS Apple Silicon (arm64)** | `RedBookBelarus-macos-arm64.zip` (`v1.0.2`) | 140.9 МБ | Нативное приложение для Mac M1–M4 со встроенной ГИС-картой (`WKWebView`). |
| **Windows 10/11 (x64)** | `RedBookBelarus.exe` (`v1.0.1`) | 230.9 МБ | Автономный файл для ПК со встроенной ГИС-картой (Edge WebView2). Python не требуется. |
| **Android (смартфоны / планшеты)** | `redbook-arm64-v8a.apk` (`v1.0.0`) | 160.4 МБ | Установка на реальные 64-битные Android-устройства (Android 7+). |
| **Android Emulator (ПК)** | `redbook-x86_64.apk` (`v1.0.0`) | 172.3 МБ | Запуск в эмуляторе Android Studio на Windows/Linux/macOS (`x86_64`). |
| **Web / iPhone (iOS)** | `python run.py --web` | из исходников | Локальный веб-сервер в Wi-Fi сети; на iOS открывается в Safari через `localhost` / IP ПК. |

---

## Основные разделы

Подробное описание каждого экрана, алгоритмов и пользовательских сценариев вынесено в отдельную страницу: **[docs/FEATURES.md](docs/FEATURES.md)**.

1. **Каталог видов и паспорта** — многокритериальная фильтрация по царству, категории I–IV, таксону, области, биотопу и 20 ООПТ; поиск на русском, белорусском и латинском языках; избранное.
2. **Карта РБ и ГИС-атлас** — экспресс-сканер локаций (10–100 км) и полноэкранная карта Leaflet.js со спутником, топографией и автономным векторным режимом Беларуси (поиск в радиусе 1–50 км ползунком / пресеты 3–30 км).
3. **ИИ-определитель** — локальная модель `MobileNetV3-Large` (ONNX Runtime, ~21 МБ) + морфологические подсказки, учёт области и месяца, отсечение обычных видов-двойников и посторонних объектов.
4. **Викторины и тренажёры** — 4 независимых режима: тематические тесты + эко-турнир (`56` статических вопросов + фото-генератор), блиц «Красная книга / Обычный», «Экологические пары», «Полевой детектив: 3 улики» и именной сертификат.
5. **Календарь природы Беларуси** — привязка к текущей дате, 12-месячная лента, интерактивный годовой график активности и сезонные памятки/правила с фильтрацией видов.
6. **Полевой дневник натуралиста** — фиксация встреч с GPS-координатами и сжатым фото, валидация границ Беларуси, экспорт в CSV (`UTF-8 BOM` для Excel).

Весь интерфейс доступен на **русском и белорусском языках** в **светлой и тёмной темах**.

---

## Состав базы данных

| Категория | Количество |
| --- | --- |
| **Всего видов в `redbook.db`** | **515** |
| Животные / Растения / Грибы и лишайники | 213 / 245 / 57 |
| Охранные категории I / II / III / IV | 119 / 151 / 152 / 93 |
| Таксономические группы | 12 |
| Области / ООПТ | 6 / 20 |
| Базовый банк вопросов викторин | 56 (+ динамическая генерация) |

---

## Техническая часть и оптимизация

Подробный разбор архитектуры, диаграмма слоёв, обоснование стека и замеры оптимизаций находятся в **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**.

Ключевые решения:
- **Offline-First без серверов и API:** БД, 515 фотографий, векторная карта Беларуси и веса нейросети встроены в поставку. Фотографии не покидают устройство пользователя.
- **Быстрый отклик:** потокобезопасный in-memory кэш видов в `DatabaseManager` поверх SQLite `WAL`, ленивый сидер (экономия ~6.7 МБ RAM на старте), одноразовая распаковка `species_index.npz` и кэш последнего эмбеддинга по `(path, mtime_ns)`.
- **Плавный UI на ПК и смартфонах:** асинхронный debounce через `page.run_task` + `asyncio.to_thread` для ONNX и проверки сети, пагинация карточек, LRU-кэш миниатюр (`maxsize=96`), `cache_width` на изображениях, точечные обновления без сброса прокрутки.
- **Надёжная поставка:** `LocalAssetServer` (`HTTP/1.1` Keep-Alive, кэширование, запрет листинга `403`), миграция БД по пересечению колонок при обновлениях, изоляция пользовательских данных в `%LOCALAPPDATA%\RedBookBelarus` (Windows EXE) и `FLET_APP_STORAGE_DATA` (Android APK).
- **Безопасность и QA:** экранирование CSV от формульных инъекций, `68` изолированных автотестов `pytest`, автоматическая проверка дизайн-системы v2.1 и синтаксиса JS (`node --check`) в GitHub Actions.

---

## Быстрый старт из исходников

```bash
git clone https://github.com/Hitguber228/Redbook-RB.git
cd Redbook-RB
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

Запуск настольной версии:
```bash
python run.py
```

Запуск веб-режима (для браузера и iPhone в локальной сети):
```bash
python run.py --web
```

Запуск автотестов:
```bash
pip install pytest
python -m pytest -v
```

Инструкции по самостоятельной сборке Windows `.exe` и Android `.apk`: [packaging/README.md](packaging/README.md).

---

## Структура репозитория

```text
Redbook-RB/
├── .github/
│   ├── workflows/ci.yml              # GitHub Actions: pytest + node --check
│   ├── ISSUE_TEMPLATE/               # Шаблоны баг-репортов и идей
│   └── PULL_REQUEST_TEMPLATE.md
├── assets/
│   ├── ai/                           # MobileNetV3-Large ONNX, species_index.npz, обычные виды
│   ├── fonts/                        # Literata и Golos Text (400/500/600)
│   ├── images/species/               # 515 фотографий охраняемых видов
│   ├── map/                          # Leaflet.js ГИС-карта (index.html, map_data.js, GeoJSON)
│   └── icon.png / icon.ico / splash_android.png
├── docs/
│   ├── FEATURES.md                   # Полное описание всех функций и экранов
│   ├── ARCHITECTURE.md               # Архитектура, решения и оптимизация
│   ├── RELEASE_NOTES_v1.0.0.md       # Заметки к релизу v1.0.0
│   └── RELEASE_NOTES_v1.0.1.md       # Заметки к патч-релизу v1.0.1 (Windows)
├── packaging/README.md               # Инструкции сборки EXE / APK / Web
├── scripts/                          # Утилиты калибровки и синхронизации БД/индекса
├── src/
│   ├── database/                     # db.py (WAL + кэш), seed_data.py, species_be_data.py
│   ├── services/                     # ai_service, quiz_service, phenology_service, local_asset_server, desktop_map_host
│   ├── ui/                           # theme.py, base_view.py, scroll_helper.py, views/*
│   ├── domain_constants.py           # Нормализация RU/BE/LAT, области, 20 ООПТ, таксоны
│   ├── main.py                       # Оболочка RedBookApp (SafeArea, Android Back)
│   └── utils.py                      # Кроссплатформенные пути, миграция БД, кэш миниатюр
├── tests/                            # 68 unit- и интеграционных тестов
├── main.py / run.py                  # Точки входа (упакованные сборки / разработка)
├── redbook.db                        # Эталонная офлайн-база SQLite (515 видов)
├── pyproject.toml / requirements.txt # Конфигурация Flet/Android и зависимости
├── CHANGELOG.md                      # История версий
├── CONTRIBUTING.md                   # Руководство для контрибьюторов
├── SECURITY.md                       # Политика безопасности и приватности
└── LICENSE                           # Лицензия MIT
```

---

## Лицензия

Исходный код проекта распространяется под лицензией **[MIT](LICENSE)** — подробности доступны на отдельной вкладке репозитория.
