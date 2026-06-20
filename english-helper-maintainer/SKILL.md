---
name: english-helper-maintainer
description: Maintain this repository's Windows English Helper Python app. Use when changing or troubleshooting the hotkey-driven clipboard explanation flow, DeepSeek API client, tkinter explanation/review windows, JSON storage under data/, review scheduling, config.json/config_example.json, README usage notes, or dependency/runtime setup for this project.
---

# English Helper Maintainer

## Overview

Use this skill to make small, safe changes to the English Helper app without losing the shape of the MVP: select English text, press a global hotkey, request a JSON explanation from DeepSeek, show it in tkinter, and optionally save or review it from local JSON files.

## Project Map

- Start with `a.py` for app wiring, config defaults, event dispatch, and tkinter root setup.
- Check `modules/api_client.py` before changing model requests, response parsing, or prompt shape.
- Check `modules/clipboard.py` and `modules/hotkey.py` before changing global hotkey or selected-text behavior.
- Check `modules/storage.py` and `modules/review.py` before changing saved entry shape, dedupe behavior, or spaced-review scheduling.
- Check `modules/ui_explain.py` and `modules/ui_review.py` before changing user-facing windows or keyboard handling.
- Keep `config_example.json` aligned with `CONFIG_TEMPLATE` in `a.py`.

## Change Workflow

1. Inspect the relevant module and its callers before editing.
2. Preserve user data files in `data/` and logs in `logs/`; do not delete or rewrite them as part of ordinary code changes.
3. Keep config changes backward-compatible by merging new defaults through `CONFIG_TEMPLATE` and updating `config_example.json`.
4. Keep API responses JSON-oriented. If parsing is changed, continue to tolerate raw JSON, fenced JSON, and extra model text where practical.
5. Keep tkinter UI work on the main thread. Use the existing queue/event pattern for worker results.

## Verification

- Run `python -m py_compile a.py modules/*.py` after code edits.
- For config or storage changes, run a small focused import or function-level check instead of launching the global hotkey app when possible.
- Launch `python a.py` only when validating full Windows hotkey/tkinter behavior, because it starts a long-running GUI app.
