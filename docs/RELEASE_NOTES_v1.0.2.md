# RedBook Belarus v1.0.2 (Linux & macOS)

Патч-релиз с официальными сборками **«Интерактивной Красной книги Республики Беларусь»** для **Linux (`x86_64`)** и **macOS Apple Silicon (`arm64`)**. В обеих версиях интерактивная ГИС-карта работает прямо внутри приложения без запуска внешнего браузера.

## Что скачать

| Платформа | Файл | Размер | Релиз |
| --- | --- | --- | --- |
| **Linux (x86_64)** | `RedBookBelarus-linux-x86_64.tar.gz` | 143.2 МБ | **v1.0.2** (новый) |
| **macOS Apple Silicon (arm64)** | `RedBookBelarus-macos-arm64.zip` | 140.9 МБ | **v1.0.2** (новый) |
| **Проверка целостности** | `SHA256SUMS.txt` | < 1 КБ | **v1.0.2** (обновлён) |
| **Windows 10/11 (x64)** | [RedBookBelarus.exe](https://github.com/Hitguber228/Redbook-RB/releases/download/v1.0.1/RedBookBelarus.exe) | 230.9 МБ | v1.0.1 (без изменений) |
| **Android (смартфоны / планшеты)** | [redbook-arm64-v8a.apk](https://github.com/Hitguber228/Redbook-RB/releases/download/v1.0.0/redbook-arm64-v8a.apk) | 160.4 МБ | v1.0.0 (без изменений) |
| **Android Emulator (ПК)** | [redbook-x86_64.apk](https://github.com/Hitguber228/Redbook-RB/releases/download/v1.0.0/redbook-x86_64.apk) | 172.3 МБ | v1.0.0 (без изменений) |

На **iPhone** приложение по-прежнему запускается через встроенный веб-режим (`python run.py --web`) в Safari по `localhost` или локальному IP-адресу ПК.

## Запуск на Linux (`x86_64`)

Требуется системная библиотека `libwebkit2gtk-4.1-0` (Ubuntu 22.04+, Debian 12+ и производные):

```bash
sudo apt-get install -y libwebkit2gtk-4.1-0
mkdir -p redbook && tar -xzf RedBookBelarus-linux-x86_64.tar.gz -C redbook
cd redbook && ./redbook
```

Для вставки фото из буфера обмена (`Ctrl+V`) установите `xclip` или `wl-clipboard`.

## Запуск на macOS Apple Silicon (`arm64`, M1–M4)

1. Распакуйте `RedBookBelarus-macos-arm64.zip` и перенесите `Красная книга РБ.app` в `/Applications`.
2. Поскольку сборка не подписана платным сертификатом Apple Developer, при первом запуске нажмите правой кнопкой по приложению → **Открыть** (либо выполните в терминале `xattr -cr "/Applications/Красная книга РБ.app"`).

## Изменения в v1.0.2

- **Linux (`x86_64`):** добавлен нативный WebKit2GTK-хост `packaging/linux/redbook_map_view.c` с IPC-управлением (`URL`/`SHOW`/`HIDE`/`QUIT`) и аккуратным fallback UI при отсутствии `libwebkit2gtk-4.1-0`.
- **macOS (`arm64`):** включена нативная встроенная карта `flet_webview.WebView` (`WKWebView`), добавлен `NSAllowsLocalNetworking = true` и сетевые/файловые entitlements в `pyproject.toml`.
- **Буфер обмена и подсказки:** кроссплатформенная обработка `NotImplementedError` и отсутствия `xclip`/`wl-clipboard` в `AIScannerView`, корректные горячие клавиши для Windows/Linux/macOS.
- **Автоматическая сборка и тесты:** добавлены workflow `.github/workflows/build-desktop.yml` и `.github/workflows/publish-release.yml`, расширено покрытие тестами (`71/71` `pytest` на Linux, macOS и Windows).

## Контрольные суммы SHA-256

```text
d76a1eb75906697647862b61aa65f19009d3dfdbf2bf83928401a1c22d05b16b  RedBookBelarus-linux-x86_64.tar.gz
91a0f2526f0b48401463236156382c38657ca51017c4be8b7f0a9feb0446f289  RedBookBelarus-macos-arm64.zip
```

Полный список изменений: [CHANGELOG.md](https://github.com/Hitguber228/Redbook-RB/blob/v1.0.2/CHANGELOG.md)
