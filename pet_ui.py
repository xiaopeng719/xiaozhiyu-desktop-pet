# -*- coding: utf-8 -*-
"""
小只芋桌宠 2.0 统一精致 UI 设计系统（柔樱奶白主题 · 零廉价感）
提供：
- 统一色板 THEME（保留原粉白暖色调，升级层次与留白对比）
- Windows 11 原生 DWM 柔和着色标题栏 & 圆角边框（Win10 安全回退）
- CardFrame：无黑框高质感柔影卡片（1px 玫瑰细描边 + 底部轻投影）
- PillButton：圆角胶囊按钮（支持 primary / soft / ghost / warm / danger，带流畅悬停与按压反馈）
- StyledEntry：带柔和细边框与樱粉聚焦环的现代输入框
- PillProgressBar：圆角渐变高光胶囊进度条
- apply_ttk_theme：美化 ttk.Combobox 与滚动条
"""

import ctypes
from pathlib import Path
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk
from typing import Callable, Optional, Tuple


# ==================== 柔樱奶白精致色板 ====================
THEME = {
    # 背景与分层表面
    "bg": "#FDF5F8",              # 窗口底色：空气感樱瓷奶白
    "surface": "#FBEBF1",         # 顶部轻暖浅粉卡片
    "surface_border": "#F1D4E0",  # 顶部卡片细描边
    "card": "#FFFFFF",            # 主内容纯白卡片
    "card_border": "#EDD6E0",     # 1px 玫瑰石英细描边（告别刺眼黑框）
    "card_shadow": "#F3E1E9",     # 卡片底部柔和投影线
    "inset": "#FCF7F9",           # 卡片内嵌子区块底色
    "inset_border": "#F2DFE8",    # 子区块细描边

    # 品牌主色与语义色
    "accent": "#E86390",          # 樱桃粉主色
    "accent_hover": "#D94F7E",
    "accent_press": "#C43E6C",
    "accent_soft": "#FFF0F5",     # 极浅樱粉胶囊底色
    "accent_soft_hover": "#FFE1EC",
    "accent_soft_press": "#F9CCDC",
    "accent_soft_border": "#F2C5D6",

    # 暖杏色（微博入口）
    "warm_bg": "#FFF4EB",
    "warm_hover": "#FFE7D4",
    "warm_press": "#FAD7BC",
    "warm_border": "#F2CAAE",
    "warm_fg": "#8F4014",

    # 幽灵白按钮
    "ghost_bg": "#FFFFFF",
    "ghost_hover": "#FDF0F5",
    "ghost_press": "#F8E0EA",
    "ghost_border": "#E8D0DB",
    "ghost_fg": "#6A4354",

    # 危险/停止柔和色
    "danger_bg": "#FFF1F4",
    "danger_hover": "#FFE0E8",
    "danger_press": "#F9CAD7",
    "danger_border": "#F3C0CE",
    "danger_fg": "#C2345E",

    # 文字层级（暖可可梅子墨色，比纯黑更温柔清晰）
    "ink": "#3B212D",             # 主标题/核心文本
    "ink_body": "#5C3A49",        # 正文
    "ink_muted": "#946E7F",       # 辅助说明
    "ink_accent": "#D44878",      # 强调小标题

    # 状态色
    "ok_fg": "#1D8348",
    "ok_bg": "#ECF9F2",
    "live_fg": "#D6285A",
    "live_bg": "#FFF0F5",
    "warn_fg": "#B46208",
    "warn_bg": "#FFF7E8",

    # 输入框
    "input_bg": "#FFFFFF",
    "input_border": "#E5CCD7",
    "input_focus": "#E86390",
    "select_bg": "#FFD8E7",

    # 字体族
    "font": "Microsoft YaHei UI",
}


def _hex_to_colorref(hex_color: str) -> int:
    """将 #RRGGBB 转换为 Windows COLORREF (0x00BBGGRR)"""
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return (b << 16) | (g << 8) | r


def _apply_win11_chrome(win: tk.Misc, caption_hex: str, text_hex: str, border_hex: str):
    """在 Windows 11 上将原生标题栏着色为柔和樱白并启用圆角（旧系统自动静默忽略）"""
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        if not hwnd:
            hwnd = win.winfo_id()
        dwm = ctypes.windll.dwmapi

        # DWMWA_WINDOW_CORNER_PREFERENCE = 33 -> DWMWCP_ROUND (2)
        corner = ctypes.c_int(2)
        dwm.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(corner), ctypes.sizeof(corner))

        # DWMWA_BORDER_COLOR = 34
        b_col = ctypes.c_int(_hex_to_colorref(border_hex))
        dwm.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(b_col), ctypes.sizeof(b_col))

        # DWMWA_CAPTION_COLOR = 35
        c_col = ctypes.c_int(_hex_to_colorref(caption_hex))
        dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(c_col), ctypes.sizeof(c_col))

        # DWMWA_TEXT_COLOR = 36
        t_col = ctypes.c_int(_hex_to_colorref(text_hex))
        dwm.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(t_col), ctypes.sizeof(t_col))
    except Exception:
        pass


def apply_window_theme(win: tk.Toplevel, icon_path: Optional[Path] = None, topmost: bool = True):
    """为任意子窗口统一应用精致主题背景、图标与 Win11 柔和标题栏"""
    win.configure(bg=THEME["bg"])
    win.attributes("-topmost", topmost)
    if icon_path and Path(icon_path).exists():
        try:
            win.iconbitmap(str(icon_path))
        except Exception:
            pass
    # 延迟一拍确保 HWND 已就绪
    win.after(10, lambda: _apply_win11_chrome(win, THEME["bg"], THEME["ink"], THEME["card_border"]))


def apply_ttk_theme(root: tk.Misc):
    """将 ttk 下拉框与滚动条统一美化为柔樱奶白风格（消除 Win98 灰框）"""
    try:
        style = ttk.Style(root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure(
            "Sakura.TCombobox",
            fieldbackground=THEME["input_bg"],
            background=THEME["accent_soft"],
            foreground=THEME["ink"],
            bordercolor=THEME["input_border"],
            lightcolor=THEME["input_border"],
            darkcolor=THEME["input_border"],
            arrowcolor=THEME["ink_accent"],
            padding=(6, 4),
        )
        style.map(
            "Sakura.TCombobox",
            fieldbackground=[("readonly", THEME["input_bg"]), ("focus", THEME["input_bg"])],
            bordercolor=[("focus", THEME["input_focus"]), ("hover", THEME["accent_soft_border"])],
            arrowcolor=[("hover", THEME["accent"])],
        )
        root.option_add("*TCombobox*Listbox.background", THEME["card"])
        root.option_add("*TCombobox*Listbox.foreground", THEME["ink"])
        root.option_add("*TCombobox*Listbox.selectBackground", THEME["accent_soft_hover"])
        root.option_add("*TCombobox*Listbox.selectForeground", THEME["ink"])
        root.option_add("*TCombobox*Listbox.font", (THEME["font"], 9))
    except Exception:
        pass


def get_dpi(win: tk.Misc) -> float:
    try:
        return max(1.0, win.winfo_fpixels("1i") / 96.0)
    except Exception:
        return 1.0


def draw_round_rect(canvas: tk.Canvas, x1: float, y1: float, x2: float, y2: float, r: float, **kwargs):
    """在 Canvas 上绘制平滑无锯齿圆角矩形（使用多段贝塞尔平滑点）"""
    r = max(1.0, min(r, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    k = r * 0.45
    pts = [
        x1 + r, y1,
        x2 - r, y1,
        x2 - k, y1,
        x2, y1 + k,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2 - k,
        x2 - k, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1 + k, y2,
        x1, y2 - k,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1 + k,
        x1 + k, y1,
    ]
    return canvas.create_polygon(pts, smooth=True, splinesteps=18, **kwargs)


class CardFrame(tk.Frame):
    """高质感柔影卡片：1px 玫瑰石英细描边 + 底部 2px 轻投影，彻底告别黑色粗框"""

    def __init__(
        self,
        master: tk.Misc,
        bg: str = THEME["card"],
        border: str = THEME["card_border"],
        shadow: str = THEME["card_shadow"],
        padx: int = 14,
        pady: int = 12,
        **kwargs,
    ):
        parent_bg = master.cget("bg") if "bg" in master.keys() else THEME["bg"]
        super().__init__(master, bg=parent_bg, bd=0, highlightthickness=0, **kwargs)

        # 底部柔和微影层
        self._shadow_wrap = tk.Frame(self, bg=shadow, bd=0, highlightthickness=0)
        self._shadow_wrap.pack(fill=tk.BOTH, expand=True)

        # 1px 精致玫瑰细边框容器（底部留 2px 露出投影）
        self._border_wrap = tk.Frame(self._shadow_wrap, bg=border, bd=0, highlightthickness=0)
        self._border_wrap.pack(fill=tk.BOTH, expand=True, padx=0, pady=(0, 2))

        # 真正放置子控件的内层卡片
        self.body = tk.Frame(self._border_wrap, bg=bg, bd=0, highlightthickness=0, padx=padx, pady=pady)
        self.body.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)


class PillButton(tk.Canvas):
    """精致圆角胶囊按钮：支持悬停渐变、按压反馈、禁用态、自动贴合布局拉伸"""

    VARIANTS = {
        "primary": (THEME["accent"], THEME["accent_hover"], THEME["accent_press"], THEME["accent"], "#FFFFFF"),
        "soft": (
            THEME["accent_soft"],
            THEME["accent_soft_hover"],
            THEME["accent_soft_press"],
            THEME["accent_soft_border"],
            THEME["ink"],
        ),
        "ghost": (
            THEME["ghost_bg"],
            THEME["ghost_hover"],
            THEME["ghost_press"],
            THEME["ghost_border"],
            THEME["ghost_fg"],
        ),
        "warm": (
            THEME["warm_bg"],
            THEME["warm_hover"],
            THEME["warm_press"],
            THEME["warm_border"],
            THEME["warm_fg"],
        ),
        "danger": (
            THEME["danger_bg"],
            THEME["danger_hover"],
            THEME["danger_press"],
            THEME["danger_border"],
            THEME["danger_fg"],
        ),
    }

    def __init__(
        self,
        master: tk.Misc,
        text: str = "",
        command: Optional[Callable[[], None]] = None,
        variant: str = "soft",
        font_size: int = 9,
        bold: bool = True,
        padx: int = 12,
        pady: int = 7,
        radius: int = 10,
        parent_bg: Optional[str] = None,
        **kwargs,
    ):
        bg_outer = parent_bg or (master.cget("bg") if "bg" in master.keys() else THEME["bg"])
        self._text = text
        self._command = command
        self._variant = variant if variant in self.VARIANTS else "soft"
        self._font_tuple = (THEME["font"], font_size, "bold") if bold else (THEME["font"], font_size)
        self._padx = padx
        self._pady = pady
        self._radius = radius
        self._state = "normal"
        self._hovered = False
        self._pressed = False

        req_w, req_h = self._measure_min_size()
        super().__init__(
            master,
            width=req_w,
            height=req_h,
            bg=bg_outer,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
            **kwargs,
        )

        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self._redraw()

    def _measure_min_size(self) -> Tuple[int, int]:
        try:
            f = tkfont.Font(family=self._font_tuple[0], size=self._font_tuple[1], weight="bold" if len(self._font_tuple) > 2 else "normal")
            tw = f.measure(self._text)
            th = f.metrics("linespace")
        except Exception:
            tw = len(self._text) * 14
            th = 18
        return max(44, tw + self._padx * 2 + 4), max(26, th + self._pady * 2 + 2)

    def _palette(self) -> Tuple[str, str, str]:
        base, hov, prs, bdr, fg = self.VARIANTS[self._variant]
        if self._state == "disabled":
            return "#F4ECF0", "#E8DCE2", "#B39AA6"
        if self._pressed:
            return prs, bdr, fg
        if self._hovered:
            return hov, bdr, fg
        return base, bdr, fg

    def _redraw(self):
        w = max(self.winfo_width(), int(self["width"]))
        h = max(self.winfo_height(), int(self["height"]))
        self.delete("all")
        fill_col, border_col, fg_col = self._palette()
        r = min(self._radius, max(4, (h - 4) // 2))
        # 微弱底边立体感（主按钮更清晰）
        if self._variant == "primary" and not self._pressed and self._state != "disabled":
            draw_round_rect(self, 1, 2, w - 1, h - 1, r, fill="#D84D7C", outline="")
            draw_round_rect(self, 1, 1, w - 1, h - 2.5, r, fill=fill_col, outline=border_col, width=1)
        else:
            y_off = 1 if self._pressed else 0
            draw_round_rect(self, 1, 1 + y_off, w - 1, h - 1, r, fill=fill_col, outline=border_col, width=1)

        ty = h / 2.0 + (0.5 if self._pressed else -0.5)
        self.create_text(w / 2.0, ty, text=self._text, font=self._font_tuple, fill=fg_col, anchor="center")

    def _on_enter(self, _e):
        if self._state != "disabled":
            self._hovered = True
            self._redraw()

    def _on_leave(self, _e):
        self._hovered = False
        self._pressed = False
        self._redraw()

    def _on_press(self, _e):
        if self._state != "disabled":
            self._pressed = True
            self._redraw()

    def _on_release(self, event):
        was_pressed = self._pressed
        self._pressed = False
        self._redraw()
        if was_pressed and self._state != "disabled" and self._command:
            if 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height():
                try:
                    self._command()
                except Exception:
                    pass

    def cget(self, key: str):
        if key == "text":
            return self._text
        if key == "state":
            return self._state
        if key == "variant":
            return self._variant
        return super().cget(key)

    def config(self, cnf=None, **kw):
        return self.configure(cnf, **kw)

    def configure(self, cnf=None, **kw):
        changed = False
        if "text" in kw:
            self._text = str(kw.pop("text"))
            req_w, req_h = self._measure_min_size()
            super().configure(width=req_w, height=req_h)
            changed = True
        if "state" in kw:
            self._state = str(kw.pop("state"))
            super().configure(cursor="arrow" if self._state == "disabled" else "hand2")
            changed = True
        if "variant" in kw:
            v = str(kw.pop("variant"))
            if v in self.VARIANTS:
                self._variant = v
                changed = True
        if "command" in kw:
            self._command = kw.pop("command")
        if cnf or kw:
            super().configure(cnf, **kw)
            changed = True
        if changed:
            self._redraw()


class StyledEntry(tk.Frame):
    """带柔和玫瑰细边框与樱粉聚焦环的现代输入框"""

    def __init__(
        self,
        master: tk.Misc,
        font: Tuple = (THEME["font"], 9),
        width: Optional[int] = None,
        show: str = "",
        textvariable: Optional[tk.StringVar] = None,
        padx: int = 8,
        pady: int = 5,
    ):
        super().__init__(master, bg=THEME["input_border"], bd=0, highlightthickness=0)
        self._inner = tk.Frame(self, bg=THEME["input_bg"], bd=0, padx=padx, pady=pady)
        self._inner.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)

        ek = {
            "font": font,
            "bg": THEME["input_bg"],
            "fg": THEME["ink"],
            "insertbackground": THEME["accent"],
            "selectbackground": THEME["select_bg"],
            "selectforeground": THEME["ink"],
            "relief": "flat",
            "bd": 0,
            "highlightthickness": 0,
        }
        if width is not None:
            ek["width"] = width
        if show:
            ek["show"] = show
        if textvariable is not None:
            ek["textvariable"] = textvariable

        self.entry = tk.Entry(self._inner, **ek)
        self.entry.pack(fill=tk.BOTH, expand=True)
        self.entry.bind("<FocusIn>", lambda _e: self.configure(bg=THEME["input_focus"]))
        self.entry.bind("<FocusOut>", lambda _e: self.configure(bg=THEME["input_border"]))

    def get(self) -> str:
        return self.entry.get()

    def insert(self, index, text: str):
        return self.entry.insert(index, text)

    def delete(self, first, last=None):
        return self.entry.delete(first, last)

    def bind(self, sequence=None, func=None, add=None):
        return self.entry.bind(sequence, func, add)

    def focus_set(self):
        return self.entry.focus_set()

    def config_entry(self, **kw):
        return self.entry.config(**kw)


class PillProgressBar(tk.Canvas):
    """圆角胶囊进度条（柔和轨道 + 樱粉高光填充 + 右侧百分比文字）"""

    def __init__(self, master: tk.Misc, height: int = 16, width: int = 340, bg: str = THEME["card"]):
        super().__init__(master, width=width, height=height, bg=bg, highlightthickness=0, bd=0)
        self._ratio = 0.0
        self._h = height
        self.bind("<Configure>", lambda _e: self.redraw())

    def set_ratio(self, ratio: float):
        self._ratio = max(0.0, min(1.0, float(ratio)))
        self.redraw()

    def redraw(self):
        w = max(self.winfo_width(), int(self["width"]))
        h = max(self.winfo_height(), self._h)
        self.delete("all")
        r = h / 2.0
        # 柔和底轨
        draw_round_rect(self, 0, 1, w, h - 1, r, fill="#F8E4EC", outline="#F0D2DF", width=1)
        # 填充胶囊
        fill_w = max(h, int(round(w * self._ratio))) if self._ratio > 0.0 else 0
        if fill_w > 0:
            fill_w = min(w, fill_w)
            draw_round_rect(self, 1, 2, fill_w - 1, h - 2, max(2, r - 1), fill=THEME["accent"], outline="")
            # 顶部柔和柔光条
            if fill_w > h + 6:
                self.create_line(
                    r, 4.5, fill_w - r, 4.5,
                    fill="#F79BB9",
                    width=2,
                    capstyle=tk.ROUND,
                )


def make_header_card(
    parent: tk.Misc,
    title: str,
    subtitle: str = "",
    dpi: float = 1.0,
    right_builder: Optional[Callable[[tk.Frame], None]] = None,
) -> CardFrame:
    """统一的顶部柔粉标题卡（左侧标题+副标题，可选右侧动作按钮）"""
    card = CardFrame(
        parent,
        bg=THEME["surface"],
        border=THEME["surface_border"],
        shadow="#F4E2EA",
        padx=int(15 * dpi),
        pady=int(11 * dpi),
    )
    row = tk.Frame(card.body, bg=THEME["surface"])
    row.pack(fill=tk.X)

    left = tk.Frame(row, bg=THEME["surface"])
    left.pack(side=tk.LEFT, fill=tk.X, expand=True)

    tk.Label(
        left,
        text=title,
        font=(THEME["font"], 11, "bold"),
        fg=THEME["ink"],
        bg=THEME["surface"],
        anchor="w",
    ).pack(fill=tk.X)

    if subtitle:
        tk.Label(
            left,
            text=subtitle,
            font=(THEME["font"], 8),
            fg=THEME["ink_muted"],
            bg=THEME["surface"],
            anchor="w",
            justify=tk.LEFT,
            wraplength=int(500 * dpi),
        ).pack(fill=tk.X, pady=(int(3 * dpi), 0))

    if right_builder:
        right = tk.Frame(row, bg=THEME["surface"])
        right.pack(side=tk.RIGHT, padx=(int(10 * dpi), 0))
        right_builder(right)

    return card
