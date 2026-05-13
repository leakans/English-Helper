import keyboard


_REGISTERED_HANDLES = []


def register_hotkeys(config: dict, callbacks: dict, logger=None) -> list:
    hotkey_config = config.get("hotkeys", {})
    bindings = [
        ("explain_selection", hotkey_config.get("explain_selection", "ctrl+shift+e")),
        ("save_current", hotkey_config.get("save_current", "ctrl+enter")),
        ("open_review", hotkey_config.get("open_review", "ctrl+shift+r")),
        ("close_window", hotkey_config.get("close_window", "esc")),
    ]

    failures = []
    for action_name, combo in bindings:
        callback = callbacks.get(action_name)
        if not callback or not combo:
            continue
        try:
            handle = keyboard.add_hotkey(combo, callback, suppress=False)
            _REGISTERED_HANDLES.append(handle)
            if logger:
                logger.info("Registered hotkey %s: %s", action_name, combo)
        except Exception as exc:
            failures.append((action_name, combo, str(exc)))
            if logger:
                logger.exception("Failed to register hotkey %s: %s", action_name, combo)
            print(f"Failed to register hotkey {action_name} ({combo}): {exc}")
    return failures


def unregister_hotkeys(logger=None) -> None:
    while _REGISTERED_HANDLES:
        handle = _REGISTERED_HANDLES.pop()
        try:
            keyboard.remove_hotkey(handle)
        except Exception as exc:
            if logger:
                logger.warning("Failed to remove hotkey: %s", exc)
