from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from desktop_sync import DesktopReviewGateway, SyncConfigurationError, SyncRequestError
from review_store import DEFAULT_CATEGORY_INTERVALS


BASE_DIR = Path(__file__).resolve().parent
MASTERED_TAB_LABEL = "已熟练"
CATEGORY_DESCRIPTIONS = {
    "高频疾病": "建议每 7 天复习一次",
    "中频疾病": "建议每 14 天复习一次",
    "低频疾病": "建议每 30 天复习一次",
    "其它知识点": "当前默认每 30 天复习一次",
}
APP_BG = "#f7fbfc"
APP_BG_SOFT = "#fffdf7"
APP_CARD = "#ffffff"
APP_LINE = "#dce8ee"
APP_TEXT = "#203243"
APP_MUTED = "#708191"
APP_ACCENT = "#39a6b2"
APP_ACCENT_DEEP = "#1d798f"
APP_ACCENT_SOFT = "#e6f7f7"
APP_SUCCESS = "#52b893"
APP_WARNING = "#f1b764"
APP_DANGER = "#eb7b76"
STATUS_THEMES = {
    "overdue": {
        "background": "#fff7f6",
        "border": "#f3c4bf",
        "accent": "#eb7b76",
        "status_fg": "#ffffff",
        "text": "#5b3740",
    },
    "due_today": {
        "background": "#fffaf0",
        "border": "#f5d9a8",
        "accent": "#f1b764",
        "status_fg": "#ffffff",
        "text": "#695031",
    },
    "upcoming": {
        "background": "#f3faff",
        "border": "#cae1f7",
        "accent": "#72aeee",
        "status_fg": "#ffffff",
        "text": "#30516d",
    },
    "current": {
        "background": "#f3fcf8",
        "border": "#d2eddf",
        "accent": "#52b893",
        "status_fg": "#ffffff",
        "text": "#2d5442",
    },
    "unplanned": {
        "background": "#f6f9fc",
        "border": "#d8e1e8",
        "accent": "#96a4b3",
        "status_fg": "#ffffff",
        "text": "#40505f",
    },
    "mastered": {
        "background": "#effcf6",
        "border": "#ccebdc",
        "accent": "#43b581",
        "status_fg": "#ffffff",
        "text": "#285241",
    },
}


def shorten_text(text: str, limit: int = 44) -> str:
    cleaned = text.strip()
    if not cleaned:
        return ""
    if len(cleaned) <= limit:
        return cleaned
    return f"{cleaned[: limit - 1]}..."


class ItemEditorDialog(tk.Toplevel):
    def __init__(
        self,
        master: tk.Misc,
        *,
        categories: list[str],
        item: dict | None = None,
        default_category: str | None = None,
    ) -> None:
        super().__init__(master)
        self.result: dict | None = None
        self.item = item
        self.categories = list(categories)
        if default_category and default_category not in self.categories:
            self.categories.append(default_category)

        self.title("新增条目" if item is None else f'编辑条目：{item["name"]}')
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()

        initial_category = default_category or (item["category"] if item else "高频疾病")
        initial_interval = (
            str(item["interval_days"])
            if item
            else str(DEFAULT_CATEGORY_INTERVALS.get(initial_category, 30))
        )

        self.name_var = tk.StringVar(value=item["name"] if item else "")
        self.category_var = tk.StringVar(value=initial_category)
        self.interval_var = tk.StringVar(value=initial_interval)

        self._build_layout()
        self._load_notes(item["notes"] if item else "")
        self.category_var.trace_add("write", lambda *_: self._sync_interval())
        self.protocol("WM_DELETE_WINDOW", self._cancel)

        self.update_idletasks()
        parent_x = master.winfo_rootx()
        parent_y = master.winfo_rooty()
        parent_w = master.winfo_width()
        parent_h = master.winfo_height()
        width = self.winfo_width()
        height = self.winfo_height()
        x = parent_x + max((parent_w - width) // 2, 40)
        y = parent_y + max((parent_h - height) // 2, 40)
        self.geometry(f"+{x}+{y}")

    def _build_layout(self) -> None:
        self.configure(bg=APP_BG_SOFT)
        root = ttk.Frame(self, style="Root.TFrame", padding=18)
        root.pack(fill="both", expand=True)

        card = ttk.Frame(root, style="Card.TFrame", padding=18)
        card.pack(fill="both", expand=True)

        ttk.Label(card, text="名称", style="CardMeta.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Entry(card, textvariable=self.name_var, width=34, style="Form.TEntry").grid(
            row=1,
            column=0,
            columnspan=2,
            sticky="ew",
            pady=(4, 12),
        )

        ttk.Label(card, text="分类", style="CardMeta.TLabel").grid(row=2, column=0, sticky="w")
        ttk.Combobox(
            card,
            textvariable=self.category_var,
            state="readonly",
            values=self.categories,
            width=18,
            style="Form.TCombobox",
        ).grid(row=3, column=0, sticky="ew", pady=(4, 12), padx=(0, 10))

        ttk.Label(card, text="复习频率（天）", style="CardMeta.TLabel").grid(row=2, column=1, sticky="w")
        ttk.Entry(card, textvariable=self.interval_var, width=18, style="Form.TEntry").grid(
            row=3,
            column=1,
            sticky="ew",
            pady=(4, 12),
        )

        ttk.Label(card, text="备注", style="CardMeta.TLabel").grid(row=4, column=0, sticky="w")
        self.notes_text = tk.Text(
            card,
            width=42,
            height=6,
            font=("Microsoft YaHei UI", 10),
            bg="#fbfeff",
            fg=APP_TEXT,
            relief="flat",
            highlightthickness=1,
            highlightbackground=APP_LINE,
            highlightcolor=APP_ACCENT,
            insertbackground=APP_TEXT,
            padx=10,
            pady=8,
        )
        self.notes_text.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(4, 12))

        button_row = ttk.Frame(card, style="Card.TFrame")
        button_row.grid(row=6, column=0, columnspan=2, sticky="ew")

        if self.item is not None:
            ttk.Button(
                button_row,
                text="删除条目",
                command=self._delete,
                style="Danger.TButton",
            ).pack(side="left")
        ttk.Button(button_row, text="取消", command=self._cancel, style="Soft.TButton").pack(side="right")
        ttk.Button(button_row, text="保存", command=self._save, style="Primary.TButton").pack(
            side="right",
            padx=(0, 8),
        )

        card.grid_columnconfigure(0, weight=1)
        card.grid_columnconfigure(1, weight=1)

    def _load_notes(self, text: str) -> None:
        self.notes_text.delete("1.0", "end")
        self.notes_text.insert("1.0", text)

    def _sync_interval(self) -> None:
        category = self.category_var.get().strip()
        current_interval = self.interval_var.get().strip()
        if not current_interval or current_interval in {"7", "14", "30"}:
            default_interval = DEFAULT_CATEGORY_INTERVALS.get(category)
            if default_interval is not None:
                self.interval_var.set(str(default_interval))

    def _save(self) -> None:
        name = self.name_var.get().strip()
        category = self.category_var.get().strip()
        interval = self.interval_var.get().strip()
        notes = self.notes_text.get("1.0", "end").strip()

        if not name:
            messagebox.showwarning("信息不完整", "请填写条目名称。", parent=self)
            return
        if not category:
            messagebox.showwarning("信息不完整", "请先选择分类。", parent=self)
            return
        if not interval.isdigit() or int(interval) <= 0:
            messagebox.showwarning("频率不正确", "复习频率必须是大于 0 的天数。", parent=self)
            return

        self.result = {
            "action": "save",
            "name": name,
            "category": category,
            "interval_days": int(interval),
            "notes": notes,
        }
        self.destroy()

    def _delete(self) -> None:
        if self.item is None:
            return
        confirmed = messagebox.askyesno(
            "确认删除",
            f'确定要删除“{self.item["name"]}”吗？',
            parent=self,
        )
        if not confirmed:
            return
        self.result = {"action": "delete"}
        self.destroy()

    def _cancel(self) -> None:
        self.result = None
        self.destroy()


class SyncSettingsDialog(tk.Toplevel):
    def __init__(
        self,
        master: tk.Misc,
        *,
        current_url: str,
        current_token: str,
        status: dict,
    ) -> None:
        super().__init__(master)
        self.result: dict | None = None
        self.status = status
        self.url_var = tk.StringVar(value=current_url)
        self.token_var = tk.StringVar(value=current_token)

        self.title("同步设置")
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self._cancel)

        self._build_layout()

        self.update_idletasks()
        parent_x = master.winfo_rootx()
        parent_y = master.winfo_rooty()
        parent_w = master.winfo_width()
        parent_h = master.winfo_height()
        width = self.winfo_width()
        height = self.winfo_height()
        x = parent_x + max((parent_w - width) // 2, 40)
        y = parent_y + max((parent_h - height) // 2, 40)
        self.geometry(f"+{x}+{y}")

    def _build_layout(self) -> None:
        self.configure(bg=APP_BG_SOFT)
        root = ttk.Frame(self, style="Root.TFrame", padding=18)
        root.pack(fill="both", expand=True)

        card = ttk.Frame(root, style="AccentCard.TFrame", padding=18)
        card.pack(fill="both", expand=True)

        ttk.Label(card, text="桌面版数据同步", style="AccentSection.TLabel").grid(
            row=0,
            column=0,
            columnspan=2,
            sticky="w",
        )
        ttk.Label(
            card,
            text=str(self.status.get("title", "")),
            style="SyncStatus.TLabel",
            wraplength=520,
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(10, 2))
        ttk.Label(
            card,
            text=str(self.status.get("detail", "")),
            style="AccentMeta.TLabel",
            wraplength=520,
        ).grid(row=2, column=0, columnspan=2, sticky="w", pady=(0, 12))

        ttk.Label(card, text="同步服务地址", style="AccentMeta.TLabel").grid(row=3, column=0, sticky="w")
        ttk.Entry(card, textvariable=self.url_var, width=48, style="Form.TEntry").grid(
            row=4,
            column=0,
            columnspan=2,
            sticky="ew",
            pady=(4, 8),
        )
        ttk.Label(
            card,
            text="只填写主地址即可，例如 http://127.0.0.1:8008 或 http://192.168.3.15:8008",
            style="AccentMeta.TLabel",
            wraplength=520,
        ).grid(row=5, column=0, columnspan=2, sticky="w")

        ttk.Label(card, text="访问口令（公网部署建议填写）", style="AccentMeta.TLabel").grid(
            row=6,
            column=0,
            sticky="w",
            pady=(12, 0),
        )
        ttk.Entry(card, textvariable=self.token_var, width=48, style="Form.TEntry").grid(
            row=7,
            column=0,
            columnspan=2,
            sticky="ew",
            pady=(4, 8),
        )
        ttk.Label(
            card,
            text="如果云端同步服务启用了访问口令，这里填和服务器一致的那一串口令；本地同 Wi-Fi 使用时可以留空。",
            style="AccentMeta.TLabel",
            wraplength=520,
        ).grid(row=8, column=0, columnspan=2, sticky="w")

        button_row = ttk.Frame(card, style="AccentCard.TFrame")
        button_row.grid(row=9, column=0, columnspan=2, sticky="ew", pady=(14, 0))
        ttk.Button(
            button_row,
            text="切回本地模式",
            command=self._use_local_mode,
            style="Soft.TButton",
        ).pack(side="left")
        ttk.Button(button_row, text="取消", command=self._cancel, style="Tint.TButton").pack(side="right")
        ttk.Button(
            button_row,
            text="连接并测试",
            command=self._connect,
            style="Primary.TButton",
        ).pack(side="right", padx=(0, 8))

        card.grid_columnconfigure(0, weight=1)
        card.grid_columnconfigure(1, weight=1)

    def _connect(self) -> None:
        self.result = {
            "action": "connect",
            "sync_url": self.url_var.get().strip(),
            "sync_token": self.token_var.get().strip(),
        }
        self.destroy()

    def _use_local_mode(self) -> None:
        self.result = {"action": "local"}
        self.destroy()

    def _cancel(self) -> None:
        self.result = None
        self.destroy()


class ReminderApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("皮肤科复习提醒器")
        self.geometry("1480x900")
        self.minsize(1240, 720)

        self.store = DesktopReviewGateway(BASE_DIR)
        self.last_due_popup_date: str | None = None
        self.category_tab_widgets: dict[str, dict] = {}
        self.category_order: tuple[str, ...] = ()
        self._mousewheel_canvas: tk.Canvas | None = None

        self.stat_values: dict[str, tk.StringVar] = {}
        self.due_summary_var = tk.StringVar()
        self.activity_var = tk.StringVar()
        self.sync_status_title_var = tk.StringVar()
        self.sync_status_detail_var = tk.StringVar()
        self.feedback_var = tk.StringVar(
            value="使用方式：进入对应频率页面，点击词条右侧的“已复习”或“已熟练”，系统会立即更新进度。"
        )

        self._configure_style()
        self._build_layout()
        self.refresh_all(silent=True)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(900, self.show_due_popup)
        self.after(60 * 1000, self.schedule_background_refresh)
        self.after(30 * 60 * 1000, self.schedule_due_check)

    def _configure_style(self) -> None:
        self.configure(bg=APP_BG)
        self.option_add("*Font", "{Microsoft YaHei UI} 10")
        self.option_add("*TCombobox*Listbox.Background", APP_CARD)
        self.option_add("*TCombobox*Listbox.Foreground", APP_TEXT)
        self.option_add("*TCombobox*Listbox.selectBackground", APP_ACCENT)
        self.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
        style = ttk.Style(self)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("Root.TFrame", background=APP_BG)
        style.configure("Hero.TFrame", background=APP_CARD)
        style.configure("Card.TFrame", background=APP_CARD)
        style.configure("AccentCard.TFrame", background=APP_ACCENT_SOFT)
        style.configure("Header.TLabel", font=("Microsoft YaHei UI", 24, "bold"), background=APP_CARD, foreground=APP_TEXT)
        style.configure("HeroMeta.TLabel", font=("Microsoft YaHei UI", 10), background=APP_CARD, foreground=APP_MUTED)
        style.configure("SubHeader.TLabel", font=("Microsoft YaHei UI", 10), background=APP_CARD, foreground=APP_MUTED)
        style.configure("Section.TLabel", font=("Microsoft YaHei UI", 15, "bold"), background=APP_BG, foreground=APP_TEXT)
        style.configure("CardSection.TLabel", font=("Microsoft YaHei UI", 15, "bold"), background=APP_CARD, foreground=APP_TEXT)
        style.configure("AccentSection.TLabel", font=("Microsoft YaHei UI", 15, "bold"), background=APP_ACCENT_SOFT, foreground=APP_TEXT)
        style.configure("Meta.TLabel", font=("Microsoft YaHei UI", 10), background=APP_BG, foreground=APP_MUTED)
        style.configure("CardMeta.TLabel", font=("Microsoft YaHei UI", 10), background=APP_CARD, foreground=APP_MUTED)
        style.configure("AccentMeta.TLabel", font=("Microsoft YaHei UI", 10), background=APP_ACCENT_SOFT, foreground=APP_MUTED)
        style.configure("SyncStatus.TLabel", font=("Microsoft YaHei UI", 11, "bold"), background=APP_ACCENT_SOFT, foreground=APP_TEXT)
        style.configure("StatTitle.TLabel", font=("Microsoft YaHei UI", 10), background=APP_CARD, foreground=APP_MUTED)
        style.configure("StatValue.TLabel", font=("Microsoft YaHei UI", 20, "bold"), background=APP_CARD, foreground=APP_TEXT)
        style.configure("MiniStatTitle.TLabel", font=("Microsoft YaHei UI", 9), background=APP_CARD, foreground=APP_MUTED)
        style.configure("MiniStatValue.TLabel", font=("Microsoft YaHei UI", 14, "bold"), background=APP_CARD, foreground=APP_TEXT)
        style.configure("Notebook.TFrame", background=APP_BG)
        style.configure("App.TNotebook", background=APP_BG, borderwidth=0, tabmargins=(0, 0, 0, 0))
        style.configure(
            "App.TNotebook.Tab",
            padding=(18, 10),
            background=APP_CARD,
            foreground=APP_MUTED,
            borderwidth=0,
        )
        style.map(
            "App.TNotebook.Tab",
            background=[("selected", APP_ACCENT), ("active", APP_ACCENT_SOFT)],
            foreground=[("selected", "#ffffff"), ("active", APP_TEXT)],
        )
        style.configure(
            "Primary.TButton",
            padding=(16, 10),
            background=APP_ACCENT,
            foreground="#ffffff",
            borderwidth=0,
            focusthickness=0,
        )
        style.map(
            "Primary.TButton",
            background=[("active", APP_ACCENT_DEEP), ("pressed", APP_ACCENT_DEEP)],
            foreground=[("active", "#ffffff"), ("pressed", "#ffffff")],
        )
        style.configure(
            "Soft.TButton",
            padding=(14, 10),
            background=APP_CARD,
            foreground=APP_TEXT,
            borderwidth=1,
            relief="solid",
        )
        style.map(
            "Soft.TButton",
            background=[("active", "#f5fbfd"), ("pressed", "#edf6fb")],
            foreground=[("active", APP_TEXT), ("pressed", APP_TEXT)],
        )
        style.configure(
            "Tint.TButton",
            padding=(14, 10),
            background=APP_ACCENT_SOFT,
            foreground=APP_ACCENT_DEEP,
            borderwidth=0,
        )
        style.map(
            "Tint.TButton",
            background=[("active", "#d8f0f0"), ("pressed", "#cfeaea")],
            foreground=[("active", APP_ACCENT_DEEP), ("pressed", APP_ACCENT_DEEP)],
        )
        style.configure(
            "Danger.TButton",
            padding=(14, 10),
            background="#fff2f0",
            foreground=APP_DANGER,
            borderwidth=0,
        )
        style.map(
            "Danger.TButton",
            background=[("active", "#ffe6e2"), ("pressed", "#ffdcd6")],
            foreground=[("active", APP_DANGER), ("pressed", APP_DANGER)],
        )
        style.configure(
            "Form.TEntry",
            fieldbackground="#fbfeff",
            foreground=APP_TEXT,
            bordercolor=APP_LINE,
            lightcolor=APP_LINE,
            darkcolor=APP_LINE,
            insertcolor=APP_TEXT,
            padding=(10, 9),
        )
        style.map(
            "Form.TEntry",
            bordercolor=[("focus", APP_ACCENT)],
            lightcolor=[("focus", APP_ACCENT)],
            darkcolor=[("focus", APP_ACCENT)],
        )
        style.configure(
            "Form.TCombobox",
            fieldbackground="#fbfeff",
            background="#fbfeff",
            foreground=APP_TEXT,
            bordercolor=APP_LINE,
            lightcolor=APP_LINE,
            darkcolor=APP_LINE,
            arrowcolor=APP_ACCENT_DEEP,
            padding=(10, 9),
        )
        style.map(
            "Form.TCombobox",
            fieldbackground=[("readonly", "#fbfeff"), ("focus", "#fbfeff")],
            background=[("readonly", "#fbfeff"), ("focus", "#fbfeff")],
            foreground=[("readonly", APP_TEXT)],
            bordercolor=[("focus", APP_ACCENT)],
            lightcolor=[("focus", APP_ACCENT)],
            darkcolor=[("focus", APP_ACCENT)],
        )
        style.configure(
            "App.Vertical.TScrollbar",
            background="#d7e7ec",
            troughcolor=APP_BG,
            bordercolor=APP_BG,
            arrowcolor=APP_MUTED,
            gripcount=0,
        )

    def _build_layout(self) -> None:
        self.root_frame = ttk.Frame(self, style="Root.TFrame", padding=20)
        self.root_frame.pack(fill="both", expand=True)

        hero = ttk.Frame(self.root_frame, style="Hero.TFrame", padding=22)
        hero.pack(fill="x", pady=(0, 14))
        hero.grid_columnconfigure(0, weight=1)

        hero_body = ttk.Frame(hero, style="Hero.TFrame")
        hero_body.grid(row=0, column=0, sticky="nsew")
        ttk.Label(hero_body, text="皮肤科复习提醒器", style="Header.TLabel").pack(anchor="w")
        ttk.Label(
            hero_body,
            text="高频、中频、低频和已熟练分开查看，复习进度、提醒状态和同步情况都会集中展示。",
            style="SubHeader.TLabel",
            wraplength=780,
        ).pack(anchor="w", pady=(6, 0))
        ttk.Label(
            hero_body,
            text="先处理待复习卡片，再用“已复习”或“已熟练”快速完成更新。",
            style="HeroMeta.TLabel",
        ).pack(anchor="w", pady=(8, 0))

        action_row = ttk.Frame(hero, style="Hero.TFrame")
        action_row.grid(row=0, column=1, sticky="ne", padx=(18, 0))
        ttk.Button(action_row, text="刷新全部", command=self.refresh_all, style="Soft.TButton").pack(side="right")
        ttk.Button(action_row, text="导出记录", command=self.export_records, style="Tint.TButton").pack(
            side="right",
            padx=(0, 8),
        )
        ttk.Button(
            action_row,
            text="新增条目",
            command=lambda: self.open_item_editor(default_category="高频疾病"),
            style="Primary.TButton",
        ).pack(side="right", padx=(0, 8))

        top_cards = ttk.Frame(self.root_frame, style="Root.TFrame")
        top_cards.pack(fill="x", pady=(0, 12))
        top_cards.grid_columnconfigure(0, weight=5)
        top_cards.grid_columnconfigure(1, weight=7)

        sync_card = ttk.Frame(top_cards, style="AccentCard.TFrame", padding=16)
        sync_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        sync_header = ttk.Frame(sync_card, style="AccentCard.TFrame")
        sync_header.pack(fill="x")
        ttk.Label(sync_header, text="数据同步", style="AccentSection.TLabel").pack(side="left")
        ttk.Button(
            sync_header,
            text="同步设置",
            command=self.open_sync_settings,
            style="Tint.TButton",
        ).pack(side="right")
        ttk.Label(sync_card, textvariable=self.sync_status_title_var, style="SyncStatus.TLabel").pack(
            anchor="w",
            pady=(10, 2),
        )
        ttk.Label(
            sync_card,
            textvariable=self.sync_status_detail_var,
            style="AccentMeta.TLabel",
            wraplength=520,
        ).pack(anchor="w")

        notice_card = ttk.Frame(top_cards, style="Card.TFrame", padding=16)
        notice_card.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        ttk.Label(notice_card, text="今日提醒", style="CardSection.TLabel").pack(anchor="w")
        ttk.Label(
            notice_card,
            textvariable=self.due_summary_var,
            style="CardMeta.TLabel",
            wraplength=760,
        ).pack(anchor="w", pady=(10, 4))
        ttk.Label(
            notice_card,
            textvariable=self.activity_var,
            style="CardMeta.TLabel",
            wraplength=760,
        ).pack(anchor="w", pady=(0, 4))
        ttk.Label(notice_card, textvariable=self.feedback_var, style="CardMeta.TLabel", wraplength=760).pack(
            anchor="w"
        )

        stats = ttk.Frame(self.root_frame, style="Root.TFrame")
        stats.pack(fill="x", pady=(0, 14))
        stat_specs = [
            ("due_now", "当前待复习"),
            ("overdue", "已逾期"),
            ("completion_rate", "当前完成进度"),
            ("mastered_total", "已熟练总数"),
            ("completed_last_7_days", "近 7 天记录"),
        ]
        for column, (key, title) in enumerate(stat_specs):
            card = ttk.Frame(stats, style="Card.TFrame", padding=14)
            card.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 8, 0))
            stats.grid_columnconfigure(column, weight=1)
            self.stat_values[key] = tk.StringVar(value="0")
            ttk.Label(card, text=title, style="StatTitle.TLabel").pack(anchor="w")
            ttk.Label(card, textvariable=self.stat_values[key], style="StatValue.TLabel").pack(anchor="w", pady=(6, 0))

        self.notebook_host = ttk.Frame(self.root_frame, style="Root.TFrame")
        self.notebook_host.pack(fill="both", expand=True)
        self._build_category_tabs()

    def _build_category_tabs(self) -> None:
        if hasattr(self, "notebook"):
            self.notebook.destroy()

        self.category_order = tuple(self.store.available_categories())
        self.category_tab_widgets = {}

        self.notebook = ttk.Notebook(self.notebook_host, style="App.TNotebook")
        self.notebook.pack(fill="both", expand=True)

        for category in self.category_order:
            tab = ttk.Frame(self.notebook, style="Notebook.TFrame", padding=14)
            self.notebook.add(tab, text=category)
            self.category_tab_widgets[category] = self._create_active_category_tab(tab, category)

        mastered_tab = ttk.Frame(self.notebook, style="Notebook.TFrame", padding=14)
        self.notebook.add(mastered_tab, text=MASTERED_TAB_LABEL)
        self.category_tab_widgets[MASTERED_TAB_LABEL] = self._create_mastered_tab(mastered_tab)

    def _create_scrollable_body(self, tab: ttk.Frame) -> tuple[tk.Canvas, ttk.Frame]:
        canvas_holder = ttk.Frame(tab, style="Root.TFrame")
        canvas_holder.pack(fill="both", expand=True)

        canvas = tk.Canvas(canvas_holder, background=APP_BG, highlightthickness=0, borderwidth=0)
        scrollbar = ttk.Scrollbar(
            canvas_holder,
            orient="vertical",
            command=canvas.yview,
            style="App.Vertical.TScrollbar",
        )
        content = ttk.Frame(canvas, style="Root.TFrame")

        content_window = canvas.create_window((0, 0), window=content, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        content.bind(
            "<Configure>",
            lambda _event, current_canvas=canvas: current_canvas.configure(
                scrollregion=current_canvas.bbox("all")
            ),
        )
        canvas.bind(
            "<Configure>",
            lambda event, current_canvas=canvas, window_id=content_window: current_canvas.itemconfigure(
                window_id,
                width=event.width,
            ),
        )
        canvas.bind("<Enter>", lambda _event, current_canvas=canvas: self._bind_mousewheel(current_canvas))
        canvas.bind("<Leave>", lambda _event: self._unbind_mousewheel())

        return canvas, content

    def _create_active_category_tab(self, tab: ttk.Frame, category: str) -> dict:
        header = ttk.Frame(tab, style="Card.TFrame", padding=16)
        header.pack(fill="x", pady=(0, 12))
        header.grid_columnconfigure(0, weight=1)

        text_block = ttk.Frame(header, style="Card.TFrame")
        text_block.grid(row=0, column=0, sticky="ew")
        ttk.Label(text_block, text=category, style="CardSection.TLabel").pack(anchor="w")
        ttk.Label(
            text_block,
            text=f'{CATEGORY_DESCRIPTIONS.get(category, "按该分类设定的频率复习")}，可直接点击“已复习”或“已熟练”。',
            style="CardMeta.TLabel",
            wraplength=820,
        ).pack(anchor="w", pady=(6, 0))
        ttk.Label(
            text_block,
            text="卡片已缩小并按两列排列，优先显示逾期和临近到期的词条。",
            style="CardMeta.TLabel",
        ).pack(anchor="w", pady=(6, 0))
        ttk.Button(
            header,
            text="新增本类条目",
            command=lambda current_category=category: self.open_item_editor(default_category=current_category),
            style="Primary.TButton",
        ).grid(row=0, column=1, sticky="ne", padx=(18, 0))

        stats_frame = ttk.Frame(tab, style="Root.TFrame")
        stats_frame.pack(fill="x", pady=(0, 10))
        stat_specs = [
            ("total", "活跃词条"),
            ("due_now", "待复习"),
            ("overdue", "已逾期"),
            ("progress", "完成进度"),
        ]
        stat_vars: dict[str, tk.StringVar] = {}
        for column, (key, title) in enumerate(stat_specs):
            card = ttk.Frame(stats_frame, style="Card.TFrame", padding=12)
            card.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 8, 0))
            stats_frame.grid_columnconfigure(column, weight=1)
            stat_vars[key] = tk.StringVar(value="0")
            ttk.Label(card, text=title, style="MiniStatTitle.TLabel").pack(anchor="w")
            ttk.Label(card, textvariable=stat_vars[key], style="MiniStatValue.TLabel").pack(anchor="w", pady=(4, 0))

        canvas, content = self._create_scrollable_body(tab)
        return {
            "stats": stat_vars,
            "content": content,
            "canvas": canvas,
        }

    def _create_mastered_tab(self, tab: ttk.Frame) -> dict:
        header = ttk.Frame(tab, style="Card.TFrame", padding=16)
        header.pack(fill="x", pady=(0, 12))
        header.grid_columnconfigure(0, weight=1)

        text_block = ttk.Frame(header, style="Card.TFrame")
        text_block.grid(row=0, column=0, sticky="ew")
        ttk.Label(text_block, text="已熟练", style="CardSection.TLabel").pack(anchor="w")
        ttk.Label(
            text_block,
            text="这里保存已经掌握、不再进入后续复习轮次的词条；需要时可以恢复到复习队列。",
            style="CardMeta.TLabel",
            wraplength=820,
        ).pack(anchor="w", pady=(6, 0))
        ttk.Label(
            text_block,
            text="已熟练词条会保留原分类信息和完整历史记录。",
            style="CardMeta.TLabel",
        ).pack(anchor="w", pady=(6, 0))
        ttk.Button(header, text="导出记录", command=self.export_records, style="Tint.TButton").grid(
            row=0,
            column=1,
            sticky="ne",
            padx=(18, 0),
        )

        stats_frame = ttk.Frame(tab, style="Root.TFrame")
        stats_frame.pack(fill="x", pady=(0, 10))
        stat_specs = [
            ("total", "已熟练词条"),
            ("last_7_days", "近 7 天新增"),
            ("categories", "涉及分类"),
        ]
        stat_vars: dict[str, tk.StringVar] = {}
        for column, (key, title) in enumerate(stat_specs):
            card = ttk.Frame(stats_frame, style="Card.TFrame", padding=12)
            card.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 8, 0))
            stats_frame.grid_columnconfigure(column, weight=1)
            stat_vars[key] = tk.StringVar(value="0")
            ttk.Label(card, text=title, style="MiniStatTitle.TLabel").pack(anchor="w")
            ttk.Label(card, textvariable=stat_vars[key], style="MiniStatValue.TLabel").pack(anchor="w", pady=(4, 0))

        canvas, content = self._create_scrollable_body(tab)
        return {
            "stats": stat_vars,
            "content": content,
            "canvas": canvas,
        }

    def _bind_mousewheel(self, canvas: tk.Canvas) -> None:
        self._mousewheel_canvas = canvas
        self.bind_all("<MouseWheel>", self._on_mousewheel)

    def _unbind_mousewheel(self) -> None:
        self.unbind_all("<MouseWheel>")
        self._mousewheel_canvas = None

    def _on_mousewheel(self, event: tk.Event) -> None:
        if self._mousewheel_canvas is not None:
            self._mousewheel_canvas.yview_scroll(int(-event.delta / 120), "units")

    def _on_close(self) -> None:
        self.store.close()
        self.destroy()

    def _handle_error(self, title: str, error: Exception, *, silent: bool = False) -> None:
        self.feedback_var.set(f"{title}：{error}")
        if not silent:
            messagebox.showerror(title, str(error), parent=self)

    def _refresh_sync_status(self) -> None:
        status = self.store.connection_status()
        self.sync_status_title_var.set(str(status.get("title", "")))
        self.sync_status_detail_var.set(str(status.get("detail", "")))

    def open_sync_settings(self) -> None:
        dialog = SyncSettingsDialog(
            self,
            current_url=self.store.current_sync_url(),
            current_token=self.store.current_sync_token(),
            status=self.store.connection_status(),
        )
        self.wait_window(dialog)

        if not dialog.result:
            return

        action = dialog.result["action"]
        try:
            if action == "connect":
                self.store.set_sync_url(
                    dialog.result["sync_url"],
                    sync_token=dialog.result["sync_token"],
                )
                self.feedback_var.set("桌面版已切换到共享同步模式。")
            elif action == "local":
                self.store.clear_sync_url()
                self.feedback_var.set("已切回本机本地模式。")
        except (SyncConfigurationError, SyncRequestError, OSError, ValueError) as error:
            self._handle_error("同步设置失败", error)
            return

        self.refresh_all(silent=True)

    def schedule_background_refresh(self) -> None:
        self.refresh_all(silent=True)
        self.after(60 * 1000, self.schedule_background_refresh)

    def refresh_all(self, *, silent: bool = False) -> bool:
        try:
            self.store.refresh()
            if tuple(self.store.available_categories()) != self.category_order:
                self._build_category_tabs()

            dashboard = self.store.dashboard()
            self.stat_values["due_now"].set(str(dashboard["due_now"]))
            self.stat_values["overdue"].set(str(dashboard["overdue"]))
            self.stat_values["completion_rate"].set(f'{dashboard["completion_rate"]}%')
            self.stat_values["mastered_total"].set(str(dashboard["mastered_total"]))
            self.stat_values["completed_last_7_days"].set(str(dashboard["completed_last_7_days"]))

            self._refresh_sync_status()
            self._refresh_notice(dashboard)
            for category in self.category_order:
                self._refresh_active_category_tab(category)
            self._refresh_mastered_tab()
            return True
        except (SyncRequestError, OSError, ValueError, KeyError) as error:
            self._handle_error("刷新失败", error, silent=silent)
            return False

    def _refresh_notice(self, dashboard: dict) -> None:
        due_items = dashboard["due_soon"]
        if due_items:
            preview = "；".join(
                f'{item["category"]} / {item["name"]} / {item["status"]["label"]}'
                for item in due_items[:6]
            )
            if len(due_items) > 6:
                preview += f"；另外还有 {len(due_items) - 6} 项临近到期"
            self.due_summary_var.set(f"优先处理这些条目：{preview}")
        else:
            self.due_summary_var.set("今天没有待处理提醒，当前活跃词条都处于正常节奏。")

        self.activity_var.set(
            f"近 7 天一共记录了 {dashboard['completed_last_7_days']} 次动作，其中新增已熟练 {dashboard['mastered_last_7_days']} 项；当前已熟练总数 {dashboard['mastered_total']} 项。"
        )

    def _refresh_active_category_tab(self, category: str) -> None:
        widgets = self.category_tab_widgets[category]
        content = widgets["content"]
        for child in content.winfo_children():
            child.destroy()

        content.grid_columnconfigure(0, weight=1, uniform="item-col")
        content.grid_columnconfigure(1, weight=1, uniform="item-col")

        items = self.store.list_items(category=category)
        due_now = [item for item in items if item["status"]["code"] in {"overdue", "due_today"}]
        overdue = [item for item in items if item["status"]["code"] == "overdue"]
        progress = round(((len(items) - len(due_now)) / len(items)) * 100) if items else 0

        widgets["stats"]["total"].set(str(len(items)))
        widgets["stats"]["due_now"].set(str(len(due_now)))
        widgets["stats"]["overdue"].set(str(len(overdue)))
        widgets["stats"]["progress"].set(f"{progress}%")

        if not items:
            empty_card = ttk.Frame(content, style="Card.TFrame", padding=20)
            empty_card.grid(row=0, column=0, columnspan=2, sticky="ew", padx=4, pady=4)
            ttk.Label(empty_card, text="这个分类下当前没有活跃词条。", style="CardSection.TLabel").pack(anchor="w")
            ttk.Label(
                empty_card,
                text="可能都被标记为已熟练了，或者你还没录入本类条目。",
                style="CardMeta.TLabel",
            ).pack(anchor="w", pady=(6, 0))
            return

        for index, item in enumerate(items):
            self._create_active_item_card(content, item, index)

    def _create_active_item_card(self, parent: ttk.Frame, item: dict, index: int) -> None:
        theme = STATUS_THEMES[item["status"]["code"]]
        outer = tk.Frame(parent, bg=theme["border"], padx=1, pady=1)
        outer.grid(row=index // 2, column=index % 2, sticky="nsew", padx=4, pady=4)

        card = tk.Frame(outer, bg=theme["background"], padx=12, pady=12)
        card.pack(fill="both", expand=True)

        title_row = tk.Frame(card, bg=theme["background"])
        title_row.pack(fill="x")

        tk.Label(
            title_row,
            text=item["name"],
            bg=theme["background"],
            fg=theme["text"],
            font=("Microsoft YaHei UI", 13, "bold"),
            anchor="w",
        ).pack(side="left")
        tk.Label(
            title_row,
            text=item["status"]["label"],
            bg=theme["accent"],
            fg=theme["status_fg"],
            padx=10,
            pady=4,
            font=("Microsoft YaHei UI", 9, "bold"),
        ).pack(side="right")

        history_count = item.get("history_count", len(item.get("history", [])))
        info_text = (
            f'频率 {item["interval_days"]} 天  |  最近 {item.get("last_reviewed_at") or "未记录"}'
            f'  |  下次 {item.get("next_due_at") or "未安排"}  |  累计 {history_count} 次'
        )
        tk.Label(
            card,
            text=info_text,
            bg=theme["background"],
            fg=theme["text"],
            font=("Microsoft YaHei UI", 9),
            anchor="w",
            justify="left",
            wraplength=420,
        ).pack(fill="x", pady=(8, 4))

        notes = shorten_text(item.get("notes", ""), limit=56)
        if notes:
            tk.Label(
                card,
                text=f"备注：{notes}",
                bg=theme["background"],
                fg=theme["text"],
                font=("Microsoft YaHei UI", 9),
                anchor="w",
                justify="left",
                wraplength=420,
            ).pack(fill="x")

        button_row = tk.Frame(card, bg=theme["background"])
        button_row.pack(anchor="e", pady=(8, 0))
        ttk.Button(
            button_row,
            text="已复习",
            command=lambda item_id=item["id"]: self.mark_item_reviewed(item_id),
            style="Primary.TButton",
        ).pack(side="left")
        ttk.Button(
            button_row,
            text="已熟练",
            command=lambda item_id=item["id"]: self.mark_item_mastered(item_id),
            style="Tint.TButton",
        ).pack(side="left", padx=(6, 0))
        ttk.Button(
            button_row,
            text="编辑",
            command=lambda item_id=item["id"]: self.open_item_editor(item_id=item_id),
            style="Soft.TButton",
        ).pack(side="left", padx=(6, 0))

    def _refresh_mastered_tab(self) -> None:
        widgets = self.category_tab_widgets[MASTERED_TAB_LABEL]
        content = widgets["content"]
        for child in content.winfo_children():
            child.destroy()

        content.grid_columnconfigure(0, weight=1, uniform="mastered-col")
        content.grid_columnconfigure(1, weight=1, uniform="mastered-col")

        items = self.store.list_items(mastered_only=True)
        last_7_start = date.today() - timedelta(days=6)
        recent_mastered = [
            item
            for item in items
            if item.get("mastered_at") and date.fromisoformat(item["mastered_at"]) >= last_7_start
        ]
        widgets["stats"]["total"].set(str(len(items)))
        widgets["stats"]["last_7_days"].set(str(len(recent_mastered)))
        widgets["stats"]["categories"].set(str(len({item["category"] for item in items})))

        if not items:
            empty_card = ttk.Frame(content, style="Card.TFrame", padding=20)
            empty_card.grid(row=0, column=0, columnspan=2, sticky="ew", padx=4, pady=4)
            ttk.Label(empty_card, text="目前还没有已熟练词条。", style="CardSection.TLabel").pack(anchor="w")
            ttk.Label(
                empty_card,
                text="当你确认某个词条已经熟练后，点击“已熟练”就会进入这里。",
                style="CardMeta.TLabel",
            ).pack(anchor="w", pady=(6, 0))
            return

        for index, item in enumerate(items):
            self._create_mastered_item_card(content, item, index)

    def _create_mastered_item_card(self, parent: ttk.Frame, item: dict, index: int) -> None:
        theme = STATUS_THEMES["mastered"]
        outer = tk.Frame(parent, bg=theme["border"], padx=1, pady=1)
        outer.grid(row=index // 2, column=index % 2, sticky="nsew", padx=4, pady=4)

        card = tk.Frame(outer, bg=theme["background"], padx=12, pady=12)
        card.pack(fill="both", expand=True)

        title_row = tk.Frame(card, bg=theme["background"])
        title_row.pack(fill="x")

        tk.Label(
            title_row,
            text=item["name"],
            bg=theme["background"],
            fg=theme["text"],
            font=("Microsoft YaHei UI", 13, "bold"),
            anchor="w",
        ).pack(side="left")
        tk.Label(
            title_row,
            text=f'原分类：{item["category"]}',
            bg=theme["background"],
            fg=theme["text"],
            font=("Microsoft YaHei UI", 9),
            anchor="e",
        ).pack(side="right")

        info_text = (
            f'标记熟练：{item.get("mastered_at") or "未记录"}  |  最近复习：{item.get("last_reviewed_at") or "未记录"}'
            f'  |  原频率：{item["interval_days"]} 天'
        )
        tk.Label(
            card,
            text=info_text,
            bg=theme["background"],
            fg=theme["text"],
            font=("Microsoft YaHei UI", 9),
            anchor="w",
            justify="left",
            wraplength=420,
        ).pack(fill="x", pady=(8, 4))

        notes = shorten_text(item.get("notes", ""), limit=56)
        if notes:
            tk.Label(
                card,
                text=f"备注：{notes}",
                bg=theme["background"],
                fg=theme["text"],
                font=("Microsoft YaHei UI", 9),
                anchor="w",
                justify="left",
                wraplength=420,
            ).pack(fill="x")

        button_row = tk.Frame(card, bg=theme["background"])
        button_row.pack(anchor="e", pady=(8, 0))
        ttk.Button(
            button_row,
            text="恢复复习",
            command=lambda item_id=item["id"]: self.restore_mastered_item(item_id),
            style="Tint.TButton",
        ).pack(side="left")
        ttk.Button(
            button_row,
            text="编辑",
            command=lambda item_id=item["id"]: self.open_item_editor(item_id=item_id),
            style="Soft.TButton",
        ).pack(side="left", padx=(6, 0))

    def open_item_editor(self, *, item_id: str | None = None, default_category: str | None = None) -> None:
        item = self.store.get_item(item_id) if item_id else None
        dialog = ItemEditorDialog(
            self,
            categories=self.store.available_categories(),
            item=item,
            default_category=default_category,
        )
        self.wait_window(dialog)

        if not dialog.result:
            return

        action = dialog.result["action"]
        try:
            if action == "save":
                if item is None:
                    created = self.store.create_item(
                        name=dialog.result["name"],
                        category=dialog.result["category"],
                        interval_days=dialog.result["interval_days"],
                        notes=dialog.result["notes"],
                    )
                    self.feedback_var.set(f'已新增条目：{created["name"]}')
                else:
                    updated = self.store.update_item(
                        item["id"],
                        name=dialog.result["name"],
                        category=dialog.result["category"],
                        interval_days=dialog.result["interval_days"],
                        notes=dialog.result["notes"],
                    )
                    self.feedback_var.set(f'已更新条目：{updated["name"]}')
            elif action == "delete" and item is not None:
                deleted_name = item["name"]
                self.store.delete_item(item["id"])
                self.feedback_var.set(f"已删除条目：{deleted_name}")
        except (SyncRequestError, OSError, KeyError, ValueError) as error:
            self._handle_error("保存条目失败", error)
            return

        self.refresh_all(silent=True)

    def mark_item_reviewed(self, item_id: str) -> None:
        try:
            updated = self.store.mark_reviewed(item_id, reviewed_on=date.today(), note="点击已复习")
        except (SyncRequestError, OSError, KeyError, ValueError) as error:
            self._handle_error("更新复习进度失败", error)
            return

        self.feedback_var.set(
            f'{updated["name"]} 已完成复习，提醒已清除，下次提醒时间：{updated["next_due_at"]}'
        )
        self.refresh_all(silent=True)

    def mark_item_mastered(self, item_id: str) -> None:
        item = self.store.get_item(item_id)
        if item is None:
            return
        confirmed = messagebox.askyesno(
            "确认标记为已熟练",
            f'“{item["name"]}”标记为已熟练后，将不再进入后续复习轮次，但会保存在“已熟练”栏目。是否继续？',
        )
        if not confirmed:
            return

        try:
            updated = self.store.mark_mastered(item_id, mastered_on=date.today(), note="点击已熟练")
        except (SyncRequestError, OSError, KeyError, ValueError) as error:
            self._handle_error("标记已熟练失败", error)
            return

        self.feedback_var.set(
            f'{updated["name"]} 已移入“已熟练”栏目，后续不会再进入自动复习提醒。'
        )
        self.refresh_all(silent=True)

    def restore_mastered_item(self, item_id: str) -> None:
        try:
            updated = self.store.restore_to_review(
                item_id,
                restarted_on=date.today(),
                note="从已熟练恢复到复习队列",
            )
        except (SyncRequestError, OSError, KeyError, ValueError) as error:
            self._handle_error("恢复复习失败", error)
            return

        self.feedback_var.set(
            f'{updated["name"]} 已恢复到复习队列，并从今天重新开始计时，下次提醒时间：{updated["next_due_at"]}'
        )
        self.refresh_all(silent=True)

    def export_records(self) -> None:
        default_name = f"皮肤科复习记录_{date.today().isoformat()}.xlsx"
        export_path = filedialog.asksaveasfilename(
            parent=self,
            title="导出复习记录",
            initialdir=str(self.store.data_dir),
            initialfile=default_name,
            defaultextension=".xlsx",
            filetypes=[("Excel 工作簿", "*.xlsx")],
        )
        if not export_path:
            return

        try:
            saved_path = self.store.export_review_report(Path(export_path))
        except (SyncRequestError, OSError, ValueError) as error:
            self._handle_error("导出失败", error)
            return

        self.feedback_var.set(f"已导出复习记录：{saved_path}")
        messagebox.showinfo("导出完成", f"复习记录已导出到：\n{saved_path}")

    def show_due_popup(self) -> None:
        today_key = date.today().isoformat()
        if self.last_due_popup_date == today_key:
            return

        if not self.refresh_all(silent=True):
            return

        due_items = self.store.list_items(status="overdue") + self.store.list_items(status="due_today")
        if not due_items:
            self.last_due_popup_date = today_key
            return

        preview = "\n".join(
            f'• {item["category"]} / {item["name"]} / {item["status"]["label"]}'
            for item in due_items[:10]
        )
        if len(due_items) > 10:
            preview += f"\n……另外还有 {len(due_items) - 10} 项。"

        messagebox.showinfo(
            "今日复习提醒",
            f"今天有 {len(due_items)} 项需要优先处理：\n\n{preview}",
        )
        self.last_due_popup_date = today_key

    def schedule_due_check(self) -> None:
        self.show_due_popup()
        self.after(30 * 60 * 1000, self.schedule_due_check)


if __name__ == "__main__":
    app = ReminderApp()
    app.mainloop()
