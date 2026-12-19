# yiway_tweaks

Единый оптимизированный набор твиков для **exteraGram 13.4.6+** с настройками в стиле **Material Design 3 Expressive** (по мотивам `hs6`).
Автор: **@ylway**.

## Состав (16 модулей)
- **Фон и производительность**: `Async`, `Don't kill the download`, `Foreground Service`, `Exterium Reborn`
- **Интерфейс и значки**: `Cherry Badges v2` (3D-окно, `#номера`, уровни Standard/Epic, сохранение кастомных `$50` бейджей, счётчик в профиле), `Фото` (HiRez 4080px + Google Photo Picker), `Пилл`, `Эффект marquee`, `ТDesktop` (включает нативный `relativeLastSeen` в ETG 13.4.6), `Zwy Tweaks` (`CompactPlugins` + `MaterialSettingsList` без `ZwyLib`)
- **Инструменты и защита**: `Плагин экспорт` (`.plugin`, `.elyx`, `.eaf`, `.yiwaypkg` с настройками и папками), `Ярлыки`, `Анонимус стикерс`, `Локал нейм`, `МСГ эдитор`, `Link Guard` (`mmap`-индекс с 0 МБ в RAM / `Lite`-режим)

## Сборка
```bash
python3 scripts/build_elyx.py
```
Готовый файл появится в `build/yiway_tweaks.elyx`.

## Установка через ADB (с отключением дублей без удаления)
```bash
bash scripts/deploy_adb.sh
```

## Подключение GitHub (из Linux через Vivaldi)
1. В терминале выполни:
   ```bash
   gh auth login
   ```
2. Выбери: `GitHub.com` → `HTTPS` → `Yes` → `Login with a web browser`.
3. Скопируй одноразовый код из терминала, открой ссылку в Vivaldi (где ты уже залогинен) и вставь код.
4. После авторизации запусти:
   ```bash
   bash scripts/publish_github.sh yiway_tweaks
   ```
Скрипт сам создаст репозиторий, пропишет твой ник в `catalog.json` и запушит код.
