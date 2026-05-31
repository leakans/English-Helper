import json
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from .review import FEEDBACK_FUZZY, FEEDBACK_KNOWN, FEEDBACK_UNKNOWN


class ReviewWindow:
    def __init__(self, root, config: dict, review_manager):
        self.root = root
        self.config = config
        self.review_manager = review_manager
        self.window = None
        self.text_box = None
        self.status_label = None
        self.delete_button = None
        self.current_record = None
        self.answer_revealed = False
        self.last_record_id = None
        self.close_timer = None

    def open(self) -> None:
        self._ensure_window()
        self._load_next(close_if_empty=False)

    def close(self) -> None:
        self._cancel_close_timer()
        if self.is_open():
            self.window.destroy()
        self.window = None
        self.current_record = None
        self.answer_revealed = False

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

    def handle_feedback(self, feedback: str) -> None:
        if not self.current_record:
            self.close()
            return

        self.last_record_id = self.current_record.get("id")
        self.review_manager.submit_feedback(self.current_record, feedback)
        self._load_next(close_if_empty=True)

    def reveal_answer(self) -> str:
        if not self.current_record:
            return "break"
        if not self.answer_revealed:
            self.answer_revealed = True
            self._set_content(format_review_record(self.current_record))
        return "break"

    def handle_delete(self) -> None:
        if not self.current_record:
            self.close()
            return
        if not self.current_record.get("success", False):
            self._set_status("只有毕业词抽查时可以删除")
            return

        self.last_record_id = self.current_record.get("id")
        self.review_manager.delete_record(self.current_record)
        self._load_next(close_if_empty=True)

    def _ensure_window(self) -> None:
        if not self.is_open():
            self.window = tk.Toplevel(self.root)
            self.window.title("English Helper - Review")
            self.window.protocol("WM_DELETE_WINDOW", self.close)
            self.window.bind("<Escape>", lambda _event: self.close())
            self.window.bind("1", lambda _event: self.handle_feedback(FEEDBACK_KNOWN))
            self.window.bind("2", lambda _event: self.handle_feedback(FEEDBACK_FUZZY))
            self.window.bind("3", lambda _event: self.handle_feedback(FEEDBACK_UNKNOWN))
            self.window.bind("4", lambda _event: self.handle_delete())
            self.window.bind("<Return>", lambda _event: self.reveal_answer())
            self.window.bind("<KP_Enter>", lambda _event: self.reveal_answer())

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

            ttk.Button(bottom, text="认识 1", command=lambda: self.handle_feedback(FEEDBACK_KNOWN)).pack(
                side=tk.RIGHT,
                padx=(8, 0),
            )
            ttk.Button(bottom, text="模糊 2", command=lambda: self.handle_feedback(FEEDBACK_FUZZY)).pack(
                side=tk.RIGHT,
                padx=(8, 0),
            )
            ttk.Button(bottom, text="不认识 3", command=lambda: self.handle_feedback(FEEDBACK_UNKNOWN)).pack(
                side=tk.RIGHT,
                padx=(8, 0),
            )
            self.delete_button = ttk.Button(bottom, text="删除 4", command=self.handle_delete)
            self.delete_button.pack(side=tk.RIGHT, padx=(8, 0))
            self._set_delete_enabled(False)

        width = int(self.config.get("ui", {}).get("window_width", 560))
        height = int(self.config.get("ui", {}).get("window_height", 480))
        self.window.geometry(f"{width}x{height}")
        if self.config.get("ui", {}).get("always_on_top", True):
            self.window.attributes("-topmost", True)
        self.window.deiconify()
        self.window.lift()
        self.window.focus_force()

    def _load_next(self, close_if_empty: bool) -> None:
        exclude_ids = [self.last_record_id] if self.last_record_id else []
        self.current_record, status = self.review_manager.get_next_item(exclude_ids=exclude_ids)
        self.answer_revealed = False

        if not self.current_record:
            self._set_delete_enabled(False)
            self._set_content("当前没有需要复习的内容。")
            self._set_status("")
            if close_if_empty:
                self.close()
            else:
                self._schedule_close(1200)
            return

        if status == "success_sample":
            self._set_status("毕业词抽查")
            self._set_delete_enabled(True)
        else:
            self._set_status("")
            self._set_delete_enabled(False)
        self._set_content(format_review_prompt(self.current_record))

    def _set_content(self, content: str) -> None:
        self.text_box.configure(state=tk.NORMAL)
        self.text_box.delete("1.0", tk.END)
        self.text_box.insert(tk.END, content)
        self.text_box.configure(state=tk.DISABLED)

    def _set_status(self, message: str) -> None:
        if self.status_label:
            self.status_label.configure(text=message)

    def _set_delete_enabled(self, enabled: bool) -> None:
        if self.delete_button:
            self.delete_button.configure(state=tk.NORMAL if enabled else tk.DISABLED)

    def _schedule_close(self, delay_ms: int) -> None:
        self._cancel_close_timer()
        if self.is_open():
            self.close_timer = self.window.after(delay_ms, self.close)

    def _cancel_close_timer(self) -> None:
        if self.close_timer and self.is_open():
            try:
                self.window.after_cancel(self.close_timer)
            except tk.TclError:
                pass
        self.close_timer = None


def format_review_record(record: dict) -> str:
    explanation = record.get("explanation") or {}
    record_type = record.get("type") or explanation.get("type")
    review = record.get("review") or {}
    success_text = "是" if record.get("success", False) else "否"

    header = [
        f"类型：{record_type}",
        f"Level：{review.get('level', 0)}    Review Count：{review.get('review_count', 0)}    Success：{success_text}",
        "",
    ]

    if record_type in ("word", "phrase"):
        body = [
            f"内容：{record.get('text', '')}",
            "",
            f"中文：{explanation.get('chinese_meaning', '')}",
            f"英文/用法：{explanation.get('english_meaning') or explanation.get('actual_usage', '')}",
            "",
            "例句：",
            format_examples(explanation.get("example_sentences")),
        ]
    else:
        body = [
            f"原句：{record.get('text', '')}",
            "",
            f"翻译：{explanation.get('translation', '')}",
            "",
            "关键短语：",
            format_key_phrases(explanation.get("key_phrases")),
            "",
            f"简化英文：{explanation.get('simplified_english', '')}",
        ]

    return "\n".join(header + body)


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


def format_review_prompt(record: dict) -> str:
    text = (record.get("text") or "").strip()
    if text:
        return text

    explanation = record.get("explanation") or {}
    return (explanation.get("text") or "").strip()
