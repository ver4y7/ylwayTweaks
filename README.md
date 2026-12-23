# ylwayTweaks

Modular tweaks loader and catalog for exteraGram 13.4.6+ (Android 8–16).
Author: `@ylway`

The loader (`ylwayTweaks.elyx`) ships only the shared native runtime (`classes.dex`), UI, and GitHub catalog client. Tweaks are installed, updated, and removed directly from this repository (`store/tweaks/` + `catalog.json`) with SHA-256 verification.

## Tweaks

- **Background** — keep-alive engine (`Ping` / `Hook` / `Service` / `Hybrid`), `NotificationsService` chronometer, and optional plugin hibernation.
- **Download** — keeps active file downloads running in background with preview filtering and manual cancel support.
- **Badge** — Cherrygram badges (`Classic` / `Epic` / `Dev`), custom `$50` badge preservation, profile dual-icon counter, 3D showcase with native perks.
- **Photo** — HiRez limit (up to 4080px) and Google Photo Picker integration.
- **Pill** — moves Pill Stack to the main header (`pillstack.dex`).
- **Marquee** — scrolling text for long titles and names.
- **TDesktop** — TDesktop-style last seen formatting.
- **Zwy Tweaks** — CompactPlugins + Material settings list (`msl.dex`, no ZwyLib).
- **Plugin Export** — export/share `.plugin`, `.elyx`, `.eaf`, or full `.ylwaypkg` bundles with settings/data and import via file picker.
- **Shortcuts** — in-app plugin shortcuts for exteraGram menus and `tg://shortcuts` links.
- **Anonymous Stickers** — strip sticker set links when sending stickers.
- **Local Names** — local display name overrides for users and chats.
- **Message Editor** — local message edits, timestamp edits, and local deletion.
- **Security** — phishing/tracker link guard (lazy `mmap` index or lite mode).
- **Bot Login** — log in to bot accounts using their API token (native DEX).
- **Vanilla Player** — forces the default Telegram music player everywhere in exteraGram 13.4.6.
- **PSTranslate** — auto-translate plugin settings (Bing + Google with cache).

## Build

```bash
python3 scripts/build_store.py
python3 scripts/build_elyx.py
```

Output: `build/ylwayTweaks.elyx` and `store/tweaks/*.zip`.

## Install via ADB

```bash
bash scripts/deploy_adb.sh
```
