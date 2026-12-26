# RedBook Belarus v1.0.1 (Windows patch)

Минипатч для Windows-сборки **«Интерактивной Красной книги Республики Беларусь»**: интерактивная ГИС-карта теперь открывается прямо внутри окна приложения через встроенный Microsoft Edge WebView2 без перехода во внешний браузер, а отрисовка маркеров и фильтров на карте переведена на оптимизированный режим.

## Что скачать

| Платформа | Файл | Размер | Релиз |
| --- | --- | --- | --- |
| **Windows 10/11 (x64)** | `RedBookBelarus.exe` | 230.9 МБ | **v1.0.1** (обновлён) |
| **Проверка целостности** | `SHA256SUMS.txt` | < 1 КБ | **v1.0.1** (обновлён) |
| **Android (смартфоны / планшеты)** | [redbook-arm64-v8a.apk](https://github.com/Hitguber228/Redbook-RB/releases/download/v1.0.0/redbook-arm64-v8a.apk) | 160.4 МБ | v1.0.0 (без изменений) |
| **Android Emulator (ПК)** | [redbook-x86_64.apk](https://github.com/Hitguber228/Redbook-RB/releases/download/v1.0.0/redbook-x86_64.apk) | 172.3 МБ | v1.0.0 (без изменений) |

Требование для встроенной карты на Windows: **Microsoft Edge WebView2 Runtime** (предустановлен в Windows 10/11).

## Изменения в v1.0.1

- **ГИС-карта внутри приложения (Windows):** добавлен `src/services/desktop_map_host.py` на базе `pywebview` / Edge WebView2 (выделенный `.NET STA`-поток внутри процесса, учёт DPI 100/125/150%, скрытие при сворачивании и возврате по кнопке «Назад»).
- **Мгновенная смена темы и языка на карте:** переключение через `window.__redbookApplyState(...)` без перезагрузки страницы.
- **Ускорение `assets/map/index.html`:** оформление и фильтры сохранены полностью, при этом 1 277 DOM-меток заменены на единый `L.canvas` рендерер, попап и выпадающий список видов переведены на ленивый рендер (батчами по 60 элементов, debounce 80 мс), ползунок радиуса работает с debounce 60 мс без повторных запросов Nominatim.
- **Тесты и сборка:** добавлены проверки встроенного режима карты на Windows и масштабирования DPI (`68/68` тестов `pytest`, `node --check` проходит без ошибок).

## Проверка контрольной суммы Windows EXE

```powershell
Get-FileHash .\RedBookBelarus.exe -Algorithm SHA256
```

Ожидаемый SHA-256:
```text
bdb07abf1862c71d669906aaeb88b5e53d5d7bad2692869f2d0b6470b160e773
```

Полный список изменений: [CHANGELOG.md](https://github.com/Hitguber228/Redbook-RB/blob/v1.0.1/CHANGELOG.md)
