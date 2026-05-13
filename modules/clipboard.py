import re
import time
import uuid

try:
    import pyautogui
except ImportError:
    pyautogui = None

try:
    import pyperclip
except ImportError:
    pyperclip = None

try:
    import keyboard
except ImportError:
    keyboard = None


class ClipboardError(Exception):
    pass


def clean_selected_text(text: str) -> str:
    if text is None:
        return ""
    text = str(text).strip()
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def get_selected_text(
    copy_delay: float = 0.15,
    restore_clipboard: bool = True,
    trigger_hotkey: str = "",
    logger=None,
) -> str:
    if pyperclip is None:
        raise ClipboardError("缺少 pyperclip 依赖，请先运行 pip install -r requirements.txt。")
    if pyautogui is None:
        raise ClipboardError("缺少 pyautogui 依赖，请先运行 pip install -r requirements.txt。")

    old_clipboard = ""
    try:
        old_clipboard = pyperclip.paste()
    except Exception as exc:
        if logger:
            logger.warning("Failed to read old clipboard text: %s", exc)
        old_clipboard = ""

    release_keys = parse_hotkey_keys(trigger_hotkey)
    if release_keys:
        wait_for_keys_released(release_keys, logger=logger)

    sentinel = f"__ENGLISH_HELPER_COPY_SENTINEL_{uuid.uuid4().hex}__"
    sentinel_enabled = bool(old_clipboard)
    if sentinel_enabled:
        try:
            pyperclip.copy(sentinel)
            time.sleep(0.03)
        except Exception as exc:
            sentinel_enabled = False
            if logger:
                logger.warning("Failed to prepare clipboard sentinel: %s", exc)

    try:
        pyautogui.hotkey("ctrl", "c")
    except Exception as exc:
        if logger:
            logger.exception("Failed to simulate Ctrl+C")
        raise ClipboardError("无法模拟 Ctrl+C，请确认当前环境允许键盘模拟。") from exc

    time.sleep(copy_delay)

    try:
        new_clipboard = pyperclip.paste()
    except Exception as exc:
        if logger:
            logger.exception("Failed to read selected text from clipboard")
        raise ClipboardError("读取剪贴板失败，请稍后重试。") from exc

    cleaned = clean_selected_text(new_clipboard)

    copy_failed = sentinel_enabled and new_clipboard == sentinel

    # MVP 里优先不长期改动用户剪贴板：拿到文本后尝试恢复旧文本剪贴板。
    # 临时哨兵值可以避免 Ctrl+C 失败时把旧剪贴板误判成新选区。
    # 如果剪贴板原本是图片等非文本内容，pyperclip 无法完整恢复，这里只做 best-effort。
    if restore_clipboard and new_clipboard != old_clipboard:
        try:
            pyperclip.copy(old_clipboard or "")
        except Exception as exc:
            if logger:
                logger.warning("Failed to restore old clipboard text: %s", exc)

    if copy_failed:
        raise ClipboardError("未读取到选中文本，请先选中英文内容。")

    if not cleaned:
        raise ClipboardError("未读取到选中文本，请先选中英文内容。")

    return cleaned


def parse_hotkey_keys(hotkey: str) -> list:
    if not hotkey:
        return []
    return [part.strip().lower() for part in hotkey.split("+") if part.strip()]


def wait_for_keys_released(keys: list, timeout: float = 0.8, interval: float = 0.02, logger=None) -> bool:
    if keyboard is None:
        if logger:
            logger.warning("keyboard package is not installed; skipped waiting for hotkey release")
        return False

    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if not any(keyboard.is_pressed(key) for key in keys):
                return True
        except Exception as exc:
            if logger:
                logger.warning("Failed to check hotkey release state: %s", exc)
            return False
        time.sleep(interval)

    if logger:
        logger.warning("Timed out waiting for hotkey keys to be released: %s", "+".join(keys))
    return False
