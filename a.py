import json
import queue
import threading
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import messagebox

from modules import hotkey, storage
from modules.api_client import DeepSeekClient, TEMPLATE_API_KEY
from modules.classifier import classify_text
from modules.clipboard import ClipboardError, get_selected_text
from modules.logger import setup_logger
from modules.review import ReviewManager
from modules.ui_explain import ExplainWindow
from modules.ui_review import ReviewWindow


CONFIG_TEMPLATE = {
    "api": {
        "provider": "deepseek",
        "base_url": "https://api.deepseek.com",
        "api_key": "PUT_YOUR_DEEPSEEK_API_KEY_HERE",
        "model": "deepseek-chat",
        "timeout_seconds": 20,
    },
    "hotkeys": {
        "explain_selection": "ctrl+shift+e",
        "save_current": "ctrl+enter",
        "open_review": "ctrl+shift+r",
        "close_window": "esc",
    },
    "storage": {
        "vocab_path": "data/vocab.json",
        "sentences_path": "data/sentences.json",
    },
    "review": {
        "enabled": True,
        "interval_days": [0, 1, 2, 4, 7, 15, 30, 60],
        "interval_jitter_days": [0, 0, 0, 0, 0, 1, 3, 7],
    },
    "ui": {
        "always_on_top": True,
        "window_width": 560,
        "window_height": 480,
    },
}


class EnglishHelperApp:
    def __init__(self, root, project_root: Path, config: dict, logger, startup_messages=None):
        self.root = root
        self.project_root = project_root
        self.config = config
        self.logger = logger
        self.events = queue.Queue()
        self.api_client = DeepSeekClient(config, logger)
        self.explain_window = ExplainWindow(root, config, self.save_current_explanation)
        self.review_manager = ReviewManager(project_root, config, logger)
        self.review_window = ReviewWindow(root, config, self.review_manager)
        self.startup_messages = startup_messages or []
        self.hotkey_failures = []

    def start(self) -> None:
        callbacks = {
            "explain_selection": lambda: self.enqueue("explain_selection"),
            "save_current": lambda: self.enqueue("save_current"),
            "open_review": lambda: self.enqueue("open_review"),
            "close_window": lambda: self.enqueue("close_window"),
        }
        self.hotkey_failures = hotkey.register_hotkeys(self.config, callbacks, self.logger)
        self.root.after(200, self.show_startup_messages)
        self.root.after(100, self.process_events)

    def run(self) -> None:
        self.start()
        try:
            self.root.mainloop()
        finally:
            hotkey.unregister_hotkeys(self.logger)

    def enqueue(self, action: str, payload=None) -> None:
        self.events.put((action, payload))

    def process_events(self) -> None:
        try:
            while True:
                action, payload = self.events.get_nowait()
                self.handle_event(action, payload)
        except queue.Empty:
            pass
        except Exception:
            self.logger.exception("Unhandled exception while processing UI event")
            messagebox.showerror("English Helper", "程序处理事件时发生错误，详情请查看 logs/app.log。")
        finally:
            self.root.after(100, self.process_events)

    def handle_event(self, action: str, payload) -> None:
        if action == "explain_selection":
            self.start_explain_flow()
        elif action == "save_current":
            self.save_from_hotkey()
        elif action == "open_review":
            self.open_review()
        elif action == "close_window":
            self.close_current_window()
        elif action == "selection_error":
            self.explain_window.show_error(str(payload))
        elif action == "api_loading":
            self.explain_window.show_loading("正在解释，请稍候……", payload.get("text", ""))
        elif action == "api_result":
            self.explain_window.show_result(payload)
        elif action == "worker_error":
            self.explain_window.show_error(str(payload))

    def start_explain_flow(self) -> None:
        if is_api_key_missing(self.config):
            self.explain_window.show_error("请先在 config.json 中填写 DeepSeek API Key。")
            return

        worker = threading.Thread(target=self.explain_worker, daemon=True)
        worker.start()

    def explain_worker(self) -> None:
        try:
            trigger_hotkey = self.config.get("hotkeys", {}).get("explain_selection", "")
            text = get_selected_text(trigger_hotkey=trigger_hotkey, logger=self.logger)
        except ClipboardError as exc:
            self.logger.info("No selected text: %s", exc)
            self.enqueue("selection_error", str(exc))
            return
        except Exception as exc:
            self.logger.exception("Unexpected clipboard error")
            self.enqueue("worker_error", f"读取选中文本失败：{exc}")
            return

        text_type = classify_text(text)
        self.enqueue("api_loading", {"text": text, "type": text_type})

        try:
            result = self.api_client.explain_text(text, text_type)
        except Exception as exc:
            self.logger.exception("Unexpected API error")
            self.enqueue("worker_error", f"API 调用异常：{exc}")
            return

        self.enqueue("api_result", result)

    def save_current_explanation(self, explanation: dict) -> str:
        result = storage.save_explanation(self.project_root, self.config, explanation, self.logger)
        return result.get("status") or result.get("message") or "保存失败"

    def save_from_hotkey(self) -> None:
        if self.explain_window.is_open():
            self.explain_window.save_current()
        else:
            self.logger.info("Save hotkey ignored, no current explanation")

    def open_review(self) -> None:
        if not self.config.get("review", {}).get("enabled", True):
            messagebox.showinfo("English Helper", "复习功能已在 config.json 中关闭。")
            return
        self.review_window.open()

    def close_current_window(self) -> None:
        focused = self.root.focus_get()
        if self.review_window.is_open() and self.review_window.contains_focus(focused):
            self.review_window.close()
            return
        if self.explain_window.is_open() and self.explain_window.contains_focus(focused):
            self.explain_window.close()
            return
        if self.review_window.is_open():
            self.review_window.close()
        elif self.explain_window.is_open():
            self.explain_window.close()

    def show_startup_messages(self) -> None:
        messages = list(self.startup_messages)
        if is_api_key_missing(self.config):
            messages.append("请先在 config.json 中填写 DeepSeek API Key。")
        if self.hotkey_failures:
            lines = ["以下快捷键注册失败："]
            for action, combo, error in self.hotkey_failures:
                lines.append(f"{action} ({combo}): {error}")
            messages.append("\n".join(lines))
        if not messages:
            return

        title = "English Helper"
        content = "\n\n".join(messages)
        if self.hotkey_failures:
            messagebox.showwarning(title, content)
        else:
            messagebox.showinfo(title, content)


def load_config(project_root: Path, logger) -> tuple:
    config_path = project_root / "config.json"
    if not config_path.exists():
        write_config_template(config_path)
        logger.info("Created config template: %s", config_path)
        return CONFIG_TEMPLATE.copy(), ["已创建 config.json 模板，请填写 DeepSeek API Key。"]

    try:
        loaded = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = config_path.with_name(f"config.bak.{timestamp}.json")
        config_path.rename(backup_path)
        write_config_template(config_path)
        logger.exception("config.json parse failed; backed up to %s", backup_path)
        return CONFIG_TEMPLATE.copy(), [
            f"config.json 解析失败，已备份为 {backup_path.name} 并重新创建模板。"
        ]

    return deep_merge(CONFIG_TEMPLATE, loaded), []


def write_config_template(config_path: Path) -> None:
    config_path.write_text(
        json.dumps(CONFIG_TEMPLATE, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def deep_merge(defaults: dict, user_config: dict) -> dict:
    result = dict(defaults)
    for key, value in (user_config or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def is_api_key_missing(config: dict) -> bool:
    api_key = (config.get("api", {}).get("api_key") or "").strip()
    return not api_key or api_key == TEMPLATE_API_KEY


def main() -> None:
    project_root = Path(__file__).resolve().parent
    logger = setup_logger(project_root)
    logger.info("App started")

    try:
        config, startup_messages = load_config(project_root, logger)
        storage.ensure_storage(project_root, config, logger)
        root = tk.Tk()
        root.withdraw()
        app = EnglishHelperApp(root, project_root, config, logger, startup_messages)
        app.run()
    except Exception:
        logger.exception("Unhandled exception")
        raise


if __name__ == "__main__":
    main()
