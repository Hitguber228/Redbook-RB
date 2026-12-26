# Инструкция по сборке кроссплатформенных версий

Проект «Интерактивная Красная книга Республики Беларусь» собирается из единой кодовой базы Python (`Flet 1.1.2` / `Flutter`).  
Готовые бинарные версии доступны в **[GitHub Releases](https://github.com/Hitguber228/Redbook-RB/releases/tag/v1.0.0)**.

Рекомендуется выполнять сборку из локального каталога без пробелов и синхронизации OneDrive (например, `C:\dev\redbook`), чтобы PyInstaller, Gradle и Android SDK не блокировали файлы.

---

## 1. Windows Desktop (`.exe`)

Автономный однофайловый исполняемый файл `RedBookBelarus.exe` (не требует установленного Python на целевом ПК):

```powershell
# 1. Подготовка чистого зеркала проекта
robocopy "." "C:\dev\redbook" /MIR /XD .git .pytest_cache build dist dist_win tests docs scripts observation_photos packaging __pycache__ uploads field_photos /XF run.py README.md ROADMAP.md field_observations_report.csv *.docx *.spec

# 2. Установка PyInstaller и pywebview (в том же Python, где установлен Flet)
python -m pip install --upgrade pyinstaller pywebview

# 3. Сборка автономного EXE
cd C:\dev\redbook
flet pack main.py `
  --name RedBookBelarus `
  --icon assets\icon.ico `
  --distpath dist_win `
  --add-data "assets;assets" `
  --add-data "redbook.db;." `
  --hidden-import PIL.ImageGrab `
  --product-name "Красная книга Республики Беларусь" `
  --file-description "Интерактивный атлас-определитель Красной книги РБ" `
  --product-version "1.0.0" `
  --file-version "1.0.0.0" `
  --company-name "Redbook RB" `
  --copyright "2026" `
  --pyinstaller-build-args=--collect-all=onnxruntime `
  --pyinstaller-build-args=--collect-all=webview `
  --pyinstaller-build-args=--collect-all=pythonnet `
  --pyinstaller-build-args=--collect-all=clr_loader `
  --pyinstaller-build-args=--clean `
  --yes
```

Результат: `C:\dev\redbook\dist_win\RedBookBelarus.exe`.  
При запуске ресурсы читаются из `sys._MEIPASS`, а пользовательская база `redbook.db`, фото наблюдений и CSV-экспорт сохраняются в `%LOCALAPPDATA%\RedBookBelarus`.

---

## 2. Android (`.apk` для смартфонов и эмулятора)

Конфигурация сборки описана в `pyproject.toml` (`[tool.flet.android]`). Целевые архитектуры — `arm64-v8a` и `x86_64` (32-битный `armeabi-v7a` исключён, так как для него не выпускается `onnxruntime`).

```powershell
cd C:\dev\redbook
flet build apk --split-per-abi --yes --log-format plain -v
```

Готовые файлы создаются в `C:\dev\redbook\build\apk\`:
- `redbook-arm64-v8a.apk` — для реальных 64-битных Android-смартфонов и планшетов;
- `redbook-x86_64.apk` — для Android-эмулятора на ПК.

Установка через ADB:
```powershell
adb install -r build\apk\redbook-x86_64.apk
```

---

## 3. Web / iPhone (iOS PWA)

Для запуска на iPhone или коллективной работы в классе по локальной сети:

```bash
python run.py --web
```

Откройте выведенный в консоли адрес `http://<IP-адрес-ПК>:8550` в Safari на iPhone и при желании добавьте страницу на экран «Домой».
