# Contributing

Спасибо за интерес к проекту «Интерактивная Красная книга Республики Беларусь».

## Локальная настройка

Требования: Python `3.10+` (рекомендуется `3.12–3.14`), Node.js `20+` (для проверки встроенного JS в ГИС-карте).

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt pytest
python run.py
```

## Стандарты разработки

- **Коммиты:** формат [Conventional Commits](https://www.conventionalcommits.org/): `feat:`, `fix:`, `perf:`, `refactor:`, `test:`, `docs:`, `chore:`.
- **Дизайн-система v2.1:**
  - Брать цвета, отступы, шрифты (`Literata`, `Golos Text`) и радиусы исключительно из `src/ui/theme.py`.
  - Не использовать эмодзи в UI-компонентах — только векторные иконки `ft.Icons.*`.
  - Не использовать устаревшие `ft.Card(`, `SURFACE_CONTAINER_`, `AppColors.`. Соответствие проверяется автоматически тестом `test_v21_design_system_compliance_in_views`.
- **Потоки и жизненный цикл Flet:** не вызывать `.update()` из фоновых `threading.Thread` / `threading.Timer`; использовать `page.run_task(...)` и `asyncio.to_thread(...)`.
- **Кроссплатформенные пути:** для доступа к ресурсам использовать `get_assets_dir()`, для записи пользовательских данных — `get_app_data_dir()`.
- **Языковая поддержка:** любые новые элементы интерфейса и контента добавляются одновременно на русском и белорусском языках (`ru` / `be`), с учётом светлой и тёмной тем.

## Обязательные проверки перед Pull Request

```bash
python -m pytest -v
```

```bash
python -c "import re, subprocess, tempfile, os; html=open('assets/map/index.html',encoding='utf-8').read(); s=re.findall(r'<script>(.*?)</script>',html,re.S)[0]; f=tempfile.NamedTemporaryFile('w',suffix='.js',encoding='utf-8',delete=False); f.write(s); f.close(); r=subprocess.run(['node','--check',f.name]); os.unlink(f.name); raise SystemExit(r.returncode)"
```

Тесты не должны изменять рабочую базу `redbook.db` или папку `observation_photos/`.
