import json
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText


TYPE_TITLES = {
    "word": "Word",
    "phrase": "Phrase",
    "sentence": "Sentence",
}


class ExplainWindow:
    def __init__(self, root, config: dict, on_save):
        self.root = root
        self.config = config
        self.on_save = on_save
        self.window = None
        self.text_box = None
        self.status_label = None
        self.save_button = None
        self.toast_window = None
        self.current_explanation = None

    def show_loading(self, message: str, text: str = "") -> None:
        self.current_explanation = None
        self._ensure_window("English Helper")
        self._set_save_enabled(False)
        content = message
        if text:
            content += f"\n\n原文：\n{text}"
        self._set_content(content)
        self._set_status("")

    def show_error(self, message: str, text: str = "") -> None:
        self.current_explanation = None
        self._ensure_window("English Helper - Error")
        self._set_save_enabled(False)
        content = f"错误：{message}"
        if text:
            content += f"\n\n原文：\n{text}"
        self._set_content(content)
        self._set_status("")

    def show_result(self, explanation: dict) -> None:
        text_type = explanation.get("type", "sentence")
        title = TYPE_TITLES.get(text_type, "Sentence")
        self._ensure_window(f"English Helper - {title}")

        self.current_explanation = None if explanation.get("error") else explanation
        self._set_save_enabled(self.current_explanation is not None)
        self._set_content(format_explanation(explanation))
        self._set_status("")

    def save_current(self) -> None:
        if not self.current_explanation:
            self._set_status("当前没有可保存的解释结果")
            self._show_toast("当前没有可保存的解释结果")
            return

        try:
            result = self.on_save(self.current_explanation)
        except Exception as exc:
            self._set_status(f"保存失败：{exc}")
            self._show_toast("保存失败")
            return

        if result == "saved":
            self._set_status("已保存")
            self._show_toast("已保存")
        elif result == "existing":
            self._set_status("已存在于词库中")
            self._show_toast("已存在于词库中")
        else:
            self._set_status(str(result))
            self._show_toast(str(result))

    def close(self) -> None:
        self._close_toast()
        if self.is_open():
            self.window.destroy()
        self.window = None

    def is_open(self) -> bool:
        try:
            return self.window is not None and bool(self.window.winfo_exists())
        except tk.TclError:
            return False

    def contains_focus(self, widget) -> bool:
        while widget is not None:
            if widget == self.window:
                return True
            widget = getattr(widget, "master", None)
        return False

    def _ensure_window(self, title: str) -> None:
        if not self.is_open():
            self.window = tk.Toplevel(self.root)
            self.window.protocol("WM_DELETE_WINDOW", self.close)
            self.window.bind("<Escape>", lambda _event: self.close())
            self.window.bind("<Control-Return>", lambda _event: self.save_current())
            self.window.bind("<Control-KP_Enter>", lambda _event: self.save_current())

            frame = ttk.Frame(self.window, padding=10)
            frame.pack(fill=tk.BOTH, expand=True)

            self.text_box = ScrolledText(
                frame,
                wrap=tk.WORD,
                font=("Segoe UI", 10),
                padx=8,
                pady=8,
                height=20,
            )
            self.text_box.pack(fill=tk.BOTH, expand=True)

            bottom = ttk.Frame(frame)
            bottom.pack(fill=tk.X, pady=(8, 0))

            self.status_label = ttk.Label(bottom, text="")
            self.status_label.pack(side=tk.LEFT, fill=tk.X, expand=True)

            self.save_button = ttk.Button(bottom, text="保存 Ctrl+Enter", command=self.save_current)
            self.save_button.pack(side=tk.RIGHT, padx=(8, 0))
            ttk.Button(bottom, text="关闭 Esc", command=self.close).pack(side=tk.RIGHT)

        width = int(self.config.get("ui", {}).get("window_width", 560))
        height = int(self.config.get("ui", {}).get("window_height", 480))
        self.window.title(title)
        self.window.geometry(f"{width}x{height}")
        if self.config.get("ui", {}).get("always_on_top", True):
            self.window.attributes("-topmost", True)
        self.window.deiconify()
        self.window.lift()
        self.window.focus_force()

    def _set_content(self, content: str) -> None:
        self.text_box.configure(state=tk.NORMAL)
        self.text_box.delete("1.0", tk.END)
        self.text_box.insert(tk.END, content)
        self.text_box.configure(state=tk.DISABLED)

    def _set_status(self, message: str) -> None:
        if self.status_label:
            self.status_label.configure(text=message)

    def _set_save_enabled(self, enabled: bool) -> None:
        if self.save_button:
            self.save_button.configure(state=tk.NORMAL if enabled else tk.DISABLED)

    def _show_toast(self, message: str, duration_ms: int = 1600) -> None:
        if not message or not self.is_open():
            return

        self._close_toast()
        toast = tk.Toplevel(self.window)
        toast.overrideredirect(True)
        toast.attributes("-topmost", True)
        toast.configure(bg="#1f7a4d")

        label = tk.Label(
            toast,
            text=message,
            bg="#1f7a4d",
            fg="white",
            font=("Segoe UI", 10, "bold"),
            padx=14,
            pady=8,
        )
        label.pack()

        self.window.update_idletasks()
        toast.update_idletasks()

        win_x = self.window.winfo_rootx()
        win_y = self.window.winfo_rooty()
        win_w = self.window.winfo_width()
        win_h = self.window.winfo_height()
        toast_w = toast.winfo_reqwidth()
        toast_h = toast.winfo_reqheight()

        x = win_x + max(16, win_w - toast_w - 22)
        y = win_y + max(16, win_h - toast_h - 56)
        toast.geometry(f"+{x}+{y}")

        self.toast_window = toast
        toast.after(duration_ms, self._close_toast)

    def _close_toast(self) -> None:
        if self.toast_window is None:
            return
        try:
            if self.toast_window.winfo_exists():
                self.toast_window.destroy()
        except tk.TclError:
            pass
        self.toast_window = None


def format_explanation(data: dict) -> str:
    if data.get("error"):
        return f"原文：{data.get('text', '')}\n\n错误：{data.get('error_message', '未知错误')}"

    if data.get("parse_error"):
        return (
            f"原文：{data.get('text', '')}\n\n"
            f"解析失败：{data.get('error_message', '')}\n\n"
            f"原始返回：\n{data.get('raw_response', '')}"
        )

    text_type = data.get("type")
    if text_type == "word":
        return format_word(data)
    if text_type == "phrase":
        return format_phrase(data)
    return format_sentence(data)


def format_word(data: dict) -> str:
    lines = [
        f"单词：{data.get('text', '')}",
        f"音标：{data.get('phonetic', '')}",
        f"词性：{join_values(data.get('part_of_speech'))}",
        "",
        f"中文释义：{data.get('chinese_meaning', '')}",
        f"英文释义：{data.get('english_meaning', '')}",
        "",
        "常见搭配：",
        bullet_list(data.get("common_usage")),
        "",
        "例句：",
        format_examples(data.get("example_sentences")),
        "",
        f"记忆提示：{data.get('memory_hint', '')}",
        f"特殊用法：{data.get('special_usage', '')}",
    ]
    return "\n".join(lines)


def format_phrase(data: dict) -> str:
    lines = [
        f"短语：{data.get('text', '')}",
        "",
        f"中文含义：{data.get('chinese_meaning', '')}",
        f"字面含义：{data.get('literal_meaning', '')}",
        f"实际用法：{data.get('actual_usage', '')}",
        "",
        "常见场景：",
        bullet_list(data.get("common_scenarios")),
        "",
        "例句：",
        format_examples(data.get("example_sentences")),
        "",
        f"特殊用法：{data.get('special_usage', '')}",
    ]
    return "\n".join(lines)


def format_sentence(data: dict) -> str:
    lines = [
        f"原句：{data.get('text', '')}",
        "",
        f"中文翻译：{data.get('translation', '')}",
        f"句子结构：{data.get('structure', '')}",
        "",
        "关键短语：",
        format_key_phrases(data.get("key_phrases")),
        "",
        f"语境含义：{data.get('contextual_meaning', '')}",
        f"语气和用途：{data.get('tone_and_usage', '')}",
        f"简化英文改写：{data.get('simplified_english', '')}",
    ]
    return "\n".join(lines)


def join_values(value) -> str:
    if isinstance(value, list):
        return " / ".join(str(item) for item in value)
    if value is None:
        return ""
    return str(value)


def bullet_list(value) -> str:
    if not value:
        return "  - "
    if isinstance(value, list):
        return "\n".join(f"  - {item}" for item in value)
    return f"  - {value}"


def format_examples(examples) -> str:
    if not examples:
        return "  - "
    if not isinstance(examples, list):
        return f"  - {examples}"

    lines = []
    for index, item in enumerate(examples, start=1):
        if isinstance(item, dict):
            lines.append(f"  {index}. {item.get('en', '')}")
            lines.append(f"     {item.get('zh', '')}")
        else:
            lines.append(f"  {index}. {item}")
    return "\n".join(lines)


def format_key_phrases(key_phrases) -> str:
    if not key_phrases:
        return "  - "
    if not isinstance(key_phrases, list):
        return f"  - {key_phrases}"

    lines = []
    for item in key_phrases:
        if isinstance(item, dict):
            lines.append(f"  - {item.get('phrase', '')}：{item.get('meaning', '')}")
        else:
            lines.append(f"  - {json.dumps(item, ensure_ascii=False)}")
    return "\n".join(lines)
