# -*- coding: utf-8 -*-
"""
小只芋 Windows 桌面宠物 2.0（全新画风 + Live2D 灵动待机 + 专属招牌动作完整版）
核心特性：
- 3 套 2.0 全新统一画风造型（天使猫猫 / 亚文化猫耳帽棒球棍 / 冷酷枪女）+ 24 FPS 原生透明 Live2D 灵动待机
- 每个造型独有 Live2D 专属招牌动作（天使展翅撒糖 / 全垒打挥棒 / 战术瞄准架枪）+ 全造型「拿手柄打游戏」互动动作
- 8 帧侧身流畅走路精灵表 + 外星飞碟空降退场 + 双击气泡 AI 聊天 + B站开播 & 微博自动推送 + 可扩展原声声音按钮
"""

import datetime
import json
import math
import os
import queue
import random
import re
import sys
import time
import tkinter as tk
import uuid
import webbrowser
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set, Tuple

from PIL import Image, ImageDraw, ImageSequence, ImageTk

from pet_ai import AIChatWindow
from pet_audio import AudioManager, SoundboardWindow
from pet_games import GomokuWindow, MinesweeperWindow
from pet_ui import (
    THEME,
    CardFrame,
    PillButton,
    PillProgressBar,
    apply_ttk_theme,
    apply_window_theme,
    draw_round_rect,
    get_dpi,
)
from pet_bilibili import (
    BILIBILI_LIVE_URL,
    BILIBILI_SPACE_URL,
    BilibiliLiveMonitor,
)
from pet_weibo import (
    WEIBO_POLL_INTERVAL_MS,
    WEIBO_PROFILE_URL,
    WeiboMonitor,
    WeiboPost,
    WeiboSettingsDialog,
    format_weibo_snippet,
    is_newer_post,
    should_run_nolive_weibo_check,
)
from pet_dialogue import (
    CUSTOM_TIMER_DONE_QUOTES,
    EXCLUSIVE_QUOTES_ANGEL,
    EXCLUSIVE_QUOTES_GUNNER,
    EXCLUSIVE_QUOTES_SUBCULTURE,
    GAMING_QUOTES,
    GOMOKU_DRAW_QUOTES,
    GOMOKU_PET_WIN_QUOTES,
    GOMOKU_USER_WIN_QUOTES,
    GRAB_QUOTES,
    HEADPAT_QUOTES,
    HYDRATION_REMINDER_QUOTES,
    IDLE_CHATTER,
    LAND_QUOTES,
    LATE_STREAM_EGG_QUOTES,
    MILKTEA_QUOTES,
    MINESWEEPER_LOSE_QUOTES,
    MINESWEEPER_WIN_QUOTES,
    POKE_QUOTES_GUNNER,
    POKE_QUOTES_SUBCULTURE,
    POMODORO_DONE_QUOTES,
    POMODORO_START_QUOTES,
    READING_QUOTES,
    SLEEP_QUOTES,
    UFO_ARRIVE_QUOTES,
    UFO_DEPART_QUOTES,
    get_special_day_info,
    get_startup_greeting,
    get_title_info,
)
from pet_notes import ReminderCenterWindow, StickyNotesWindow
from pet_updater import APP_VERSION, UPDATE_POLL_INTERVAL_MS, PetUpdater
from pet_system import (
    TrayController,
    enable_dpi_awareness,
    get_autostart_enabled,
    get_foreground_window_title,
    get_toplevel_hwnd,
    get_work_area,
    is_another_app_fullscreen,
    resolve_user_data_dir,
    set_autostart_enabled,
    set_window_click_through,
)

enable_dpi_awareness()

if getattr(sys, "frozen", False):
    APP_DIR = Path(sys.executable).resolve().parent
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR))
else:
    APP_DIR = Path(__file__).resolve().parent
    BUNDLE_DIR = APP_DIR

ASSETS_DIR = (APP_DIR / "assets") if (APP_DIR / "assets").exists() else (BUNDLE_DIR / "assets")
DATA_DIR = resolve_user_data_dir(APP_DIR)
SAVE_PATH = DATA_DIR / "pet_save.json"
WEIBO_CONFIG_PATH = DATA_DIR / "pet_weibo_config.json"

# 好感度获取与每日投喂/互动限制配置
COMPANION_INTERVAL_MS = 60_000  # 每陪伴 1 分钟增加 1 点好感度
COMPANION_AFFECTION = 1
DAILY_MILKTEA_LIMIT = 3
MILKTEA_AFFECTION = 5
DAILY_HEADPAT_LIMIT = 5
HEADPAT_AFFECTION = 1
DAILY_AI_CHAT_LIMIT = 5
GAME_WIN_AFFECTION = 5
DAILY_GAME_WIN_LIMIT = 5
AI_CHAT_AFFECTION = 1
POMODORO_AFFECTION = 10

# B站开播轮询间隔（60 秒）与全屏检测间隔（1.5 秒）
LIVE_POLL_INTERVAL_MS = 60_000
FULLSCREEN_CHECK_MS = 1_500

# 透明色键
TRANSPARENT_KEY = "#010203"
TRANSPARENT_RGB = (1, 2, 3)

# 基础窗口画布尺寸
BASE_SPRITE_SIZE = 190
CANVAS_PAD_X = 48
CANVAS_PAD_TOP = 56
CANVAS_PAD_BOTTOM = 14


# 三造型专属招牌动作元数据
EXCLUSIVE_ACTION_INFO = {
    "angel": {
        "menu_label": "✨ 专属动作：天使展翅撒糖",
        "short_label": "✨ 天使展翅撒糖",
        "quotes": EXCLUSIVE_QUOTES_ANGEL,
        "particles": ["✦", "♥", "★", "♡"],
        "color": "#FF7AA2",
        "ambient_particles": ["✦", "♡", "★"],
    },
    "subculture": {
        "menu_label": "⚾ 专属动作：全垒打挥棒",
        "short_label": "⚾ 全垒打挥棒",
        "quotes": EXCLUSIVE_QUOTES_SUBCULTURE,
        "particles": ["⚾", "⚡", "★", "✦"],
        "color": "#B35AE2",
        "ambient_particles": ["⚡", "★", "✦"],
    },
    "gunner": {
        "menu_label": "🎯 专属动作：战术瞄准架枪",
        "short_label": "🎯 战术瞄准架枪",
        "quotes": EXCLUSIVE_QUOTES_GUNNER,
        "particles": ["🎯", "✦", "⚡", "★"],
        "color": "#E04A7B",
        "ambient_particles": ["✦", "⚡", "·"],
    },
}


def rgba_to_colorkey_photo(rgba: Image.Image) -> ImageTk.PhotoImage:
    """将 RGBA 图像安全转换为适配 Windows Tkinter -transparentcolor 的 PhotoImage"""
    w, h = rgba.size
    bg = Image.new("RGB", (w, h), TRANSPARENT_RGB)
    alpha = rgba.getchannel("A")
    hard_mask = alpha.point(lambda a: 255 if a >= 96 else 0)
    rgb = rgba.convert("RGB")
    bg.paste(rgb, (0, 0), hard_mask)
    return ImageTk.PhotoImage(bg)


class Particle:
    """桌宠画布上的轻量漂浮粒子"""

    def __init__(self, x: float, y: float, text: str, color: str, vx: float, vy: float, life: int, size: int = 13):
        self.x = x
        self.y = y
        self.text = text
        self.color = color
        self.vx = vx
        self.vy = vy
        self.life = life
        self.max_life = life
        self.size = size
        self.item_id: Optional[int] = None


class SpeechBubble:
    """高 DPI 自适应圆角透明悬浮对话气泡（支持点击关闭或触发跳转回调）"""

    def __init__(self, master: tk.Tk):
        self.win = tk.Toplevel(master)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.attributes("-transparentcolor", TRANSPARENT_KEY)
        self.win.configure(bg=TRANSPARENT_KEY)
        self.win.withdraw()

        self.canvas = tk.Canvas(
            self.win,
            bg=TRANSPARENT_KEY,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<Button-1>", self._on_click)

        self.visible = False
        self.input_mode = False
        self.hide_after_id: Optional[str] = None
        self.on_click_action: Optional[Callable[[], None]] = None
        self.on_submit_action: Optional[Callable[[str], None]] = None
        self.input_text: Optional[tk.Text] = None
        self.width = 240
        self.height = 76
        self.text_font = ("Microsoft YaHei UI", 10)

    def _on_click(self, _event=None):
        if self.input_mode:
            self._focus_input()
            return
        action = self.on_click_action
        self.hide()
        if action:
            try:
                action()
            except Exception:
                pass

    def _focus_input(self):
        if self.input_mode and self.input_text and tk.Text.winfo_exists(self.input_text):
            try:
                self.win.focus_force()
                self.input_text.focus_set()
            except Exception:
                pass

    def _destroy_input(self):
        if self.input_text is not None:
            try:
                if tk.Text.winfo_exists(self.input_text):
                    self.input_text.destroy()
            except Exception:
                pass
            self.input_text = None
        self.input_mode = False
        self.on_submit_action = None

    def _draw_rounded_rect(self, x1, y1, x2, y2, r, **kwargs):
        return draw_round_rect(self.canvas, x1, y1, x2, y2, r, **kwargs)

    def _draw_bubble_shell(self, bw: int, bh: int, tail_h: int):
        total_w = bw + 12
        total_h = bh + tail_h + 12
        self.width = total_w
        self.height = total_h
        self.canvas.configure(width=total_w, height=total_h)

        # 柔雾投影 + 瓷白樱粉精致描边气泡
        self._draw_rounded_rect(7, 8, bw + 7, bh + 8, 16, fill="#ECD4E0", outline="")
        self._draw_rounded_rect(
            4, 4, bw + 4, bh + 4, 16,
            fill="#FFFCFD",
            outline="#EB9DB9",
            width=1.5,
        )
        # 顶部柔和樱花装饰细点（双点微光点缀，精致不抢眼）
        self.canvas.create_oval(12, 10, 17, 15, fill="#F6AEC8", outline="")
        self.canvas.create_oval(20, 11, 23, 14, fill="#FAD4E3", outline="")

        tx = total_w // 2
        self.canvas.create_polygon(
            tx - 7, bh + 3,
            tx + 7, bh + 3,
            tx, bh + tail_h + 4,
            fill="#FFFCFD",
            outline="#EB9DB9",
            width=1.5,
        )
        self.canvas.create_line(
            tx - 6, bh + 4,
            tx + 6, bh + 4,
            fill="#FFFCFD",
            width=3,
        )

    def show(
        self,
        text: str,
        anchor_cx: int,
        anchor_top_y: int,
        duration_ms: int = 4600,
        topmost: bool = True,
        on_click: Optional[Callable[[], None]] = None,
    ):
        if self.hide_after_id:
            try:
                self.win.after_cancel(self.hide_after_id)
            except Exception:
                pass
            self.hide_after_id = None

        self._destroy_input()
        self.on_click_action = on_click
        self.win.attributes("-topmost", topmost)
        self.canvas.configure(cursor="hand2")
        self.canvas.delete("all")

        dpi_scale = max(1.0, self.win.winfo_fpixels("1i") / 96.0)
        max_text_w = int(248 * dpi_scale)
        pad_x = int(16 * dpi_scale)
        pad_y = int(12 * dpi_scale)
        tail_h = int(10 * dpi_scale)

        tmp_id = self.canvas.create_text(
            0, 0,
            text=text,
            font=self.text_font,
            width=max_text_w,
            anchor="nw",
            fill="#4A2535",
        )
        bbox = self.canvas.bbox(tmp_id)
        self.canvas.delete(tmp_id)
        if not bbox:
            tw, th = int(120 * dpi_scale), int(24 * dpi_scale)
        else:
            tw = max(int(72 * dpi_scale), bbox[2] - bbox[0])
            th = max(int(22 * dpi_scale), bbox[3] - bbox[1])

        bw = tw + pad_x * 2
        bh = th + pad_y * 2
        self._draw_bubble_shell(bw, bh, tail_h)

        self.canvas.create_text(
            4 + pad_x,
            4 + pad_y,
            text=text,
            font=self.text_font,
            width=max_text_w,
            anchor="nw",
            fill=THEME["ink"],
        )

        self.reposition(anchor_cx, anchor_top_y)
        self.win.deiconify()
        self.visible = True
        self.hide_after_id = self.win.after(duration_ms, self.hide)

    def show_input(
        self,
        anchor_cx: int,
        anchor_top_y: int,
        on_submit: Callable[[str], None],
        topmost: bool = True,
    ):
        """在同款粉白圆角对话气泡中打开空白输入态，Enter 直接发送，Esc 或右上角 × 关闭"""
        if self.hide_after_id:
            try:
                self.win.after_cancel(self.hide_after_id)
            except Exception:
                pass
            self.hide_after_id = None

        self._destroy_input()
        self.on_click_action = None
        self.on_submit_action = on_submit
        self.input_mode = True
        self.win.attributes("-topmost", topmost)
        self.canvas.configure(cursor="xterm")
        self.canvas.delete("all")

        dpi_scale = max(1.0, self.win.winfo_fpixels("1i") / 96.0)
        pad_x = int(16 * dpi_scale)
        pad_y = int(11 * dpi_scale)
        head_h = int(18 * dpi_scale)
        tail_h = int(10 * dpi_scale)
        input_w = int(244 * dpi_scale)
        input_h = int(42 * dpi_scale)
        bw = input_w + pad_x * 2
        bh = head_h + input_h + pad_y * 2
        self._draw_bubble_shell(bw, bh, tail_h)

        # 轻盈顶栏提示 + 悬停变色关闭按钮
        self.canvas.create_text(
            int(28 * dpi_scale),
            int(14 * dpi_scale),
            text="和小只芋聊聊 · Enter 发送 · Esc 关闭",
            font=(THEME["font"], 8),
            fill="#B58A9D",
            anchor="w",
        )
        self.canvas.create_line(
            4 + pad_x,
            4 + pad_y + head_h - int(4 * dpi_scale),
            4 + bw - pad_x,
            4 + pad_y + head_h - int(4 * dpi_scale),
            fill="#F4E2EA",
            width=1,
        )
        close_id = self.canvas.create_text(
            bw - int(6 * dpi_scale),
            int(14 * dpi_scale),
            text="×",
            font=(THEME["font"], 11, "bold"),
            fill="#CAA0B2",
            anchor="center",
        )
        self.canvas.tag_bind(close_id, "<Enter>", lambda _e: self.canvas.itemconfig(close_id, fill=THEME["accent"]))
        self.canvas.tag_bind(close_id, "<Leave>", lambda _e: self.canvas.itemconfig(close_id, fill="#CAA0B2"))
        self.canvas.tag_bind(close_id, "<Button-1>", lambda _e: self.hide())

        txt = tk.Text(
            self.canvas,
            font=self.text_font,
            bg="#FFFCFD",
            fg=THEME["ink"],
            insertbackground=THEME["accent"],
            selectbackground=THEME["select_bg"],
            selectforeground=THEME["ink"],
            bd=0,
            highlightthickness=0,
            wrap=tk.WORD,
            undo=True,
        )
        self.input_text = txt
        self.canvas.create_window(
            4 + pad_x,
            4 + pad_y + head_h,
            window=txt,
            anchor="nw",
            width=input_w,
            height=input_h,
        )

        def _handle_return(event):
            if event.state & 0x0001:  # Shift+Enter 换行
                return None
            content = txt.get("1.0", "end-1c").strip()
            cb = self.on_submit_action
            self.hide()
            if content and cb:
                cb(content)
            return "break"

        txt.bind("<Return>", _handle_return)
        txt.bind("<Escape>", lambda _e: (self.hide(), "break")[1])
        txt.bind("<Button-1>", lambda _e: self._focus_input())

        self.reposition(anchor_cx, anchor_top_y)
        self.win.deiconify()
        self.win.lift()
        self.visible = True
        self.win.after(15, self._focus_input)

    def reposition(self, anchor_cx: int, anchor_top_y: int):
        wl, wt, wr, wb = get_work_area()
        x = int(anchor_cx - self.width // 2)
        y = int(anchor_top_y - self.height + 16)
        x = max(wl + 8, min(wr - self.width - 8, x))
        y = max(wt + 8, min(wb - self.height - 8, y))
        self.win.geometry(f"{self.width}x{self.height}+{x}+{y}")

    def hide(self):
        if self.hide_after_id:
            try:
                self.win.after_cancel(self.hide_after_id)
            except Exception:
                pass
            self.hide_after_id = None
        self._destroy_input()
        self.on_click_action = None
        self.win.withdraw()
        self.visible = False


class ProfileWindow:
    """芋友档案、好感度进度与快捷操作面板（2.0 精致柔樱奶白卡片风 · 高 DPI 自适应）"""

    def __init__(self, pet: "XiaozhiyuPet"):
        self.pet = pet
        self.win: Optional[tk.Toplevel] = None
        self.preview_photo: Optional[ImageTk.PhotoImage] = None
        self.lbl_avatar: Optional[tk.Label] = None
        self.lbl_form_pill: Optional[tk.Label] = None
        self.lbl_affection: Optional[tk.Label] = None
        self.lbl_pct: Optional[tk.Label] = None
        self.lbl_title: Optional[tk.Label] = None
        self.lbl_stats: Optional[tk.Label] = None
        self.lbl_live: Optional[tk.Label] = None
        self.lbl_weibo: Optional[tk.Label] = None
        self.lbl_tools: Optional[tk.Label] = None
        self.prog_bar: Optional[PillProgressBar] = None
        self.btn_exclusive: Optional[PillButton] = None
        self.var_quiet_mute: Optional[tk.BooleanVar] = None
        self.var_quiet_full_mute: Optional[tk.BooleanVar] = None
        self.var_quiet_no_action: Optional[tk.BooleanVar] = None
        self._kpi_vals: Dict[str, tk.Label] = {}
        self._thumb_sz: int = 86

    def show(self):
        if self.win and tk.Toplevel.winfo_exists(self.win):
            self.refresh()
            self.win.deiconify()
            self.win.lift()
            return

        win = tk.Toplevel(self.pet.root)
        self.win = win
        win.title("小只芋 · 芋友档案与控制面板")
        apply_window_theme(win, icon_path=ASSETS_DIR / "app_icon.ico", topmost=True)
        win.resizable(True, True)

        dpi = get_dpi(win)
        pad_outer = int(16 * dpi)

        # 纪念日/生日限定顶部横幅
        special = get_special_day_info()
        if special:
            banner = CardFrame(
                win,
                bg="#FFE3EE",
                border="#F2B8CE",
                shadow="#F5D9E4",
                padx=int(12 * dpi),
                pady=int(7 * dpi),
            )
            banner.pack(fill=tk.X, padx=pad_outer, pady=(pad_outer, 0))
            tk.Label(
                banner.body,
                text=special[1],
                font=(THEME["font"], 9, "bold"),
                fg="#B82D5E",
                bg="#FFE3EE",
            ).pack(fill=tk.X)

        # 1. 顶部角色名片卡（柔粉云朵卡 + 奶白头像框 + 形态徽章）
        hero = CardFrame(
            win,
            bg=THEME["surface"],
            border=THEME["surface_border"],
            shadow="#F3DFE8",
            padx=int(16 * dpi),
            pady=int(14 * dpi),
        )
        hero.pack(fill=tk.X, padx=pad_outer, pady=(pad_outer, int(10 * dpi)))

        hero_row = tk.Frame(hero.body, bg=THEME["surface"])
        hero_row.pack(fill=tk.X)

        # 奶白柔框立绘头像徽章
        self._thumb_sz = int(86 * dpi)
        av_border = tk.Frame(hero_row, bg="#F0C7D8", bd=0, padx=1, pady=1)
        av_border.pack(side=tk.LEFT, padx=(0, int(14 * dpi)))
        av_inner = tk.Frame(av_border, bg="#FFFFFF", padx=int(4 * dpi), pady=int(4 * dpi))
        av_inner.pack()
        self.lbl_avatar = tk.Label(av_inner, bg="#FFFFFF")
        self.lbl_avatar.pack()

        info = tk.Frame(hero_row, bg=THEME["surface"])
        info.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        name_row = tk.Frame(info, bg=THEME["surface"])
        name_row.pack(fill=tk.X)
        tk.Label(
            name_row,
            text="小只芋",
            font=(THEME["font"], 14, "bold"),
            fg=THEME["ink"],
            bg=THEME["surface"],
            anchor="w",
        ).pack(side=tk.LEFT)

        self.lbl_form_pill = tk.Label(
            name_row,
            text="天使猫猫",
            font=(THEME["font"], 8, "bold"),
            fg=THEME["ink_accent"],
            bg="#FFFFFF",
            padx=int(8 * dpi),
            pady=int(2 * dpi),
            highlightthickness=1,
            highlightbackground="#F0C8D9",
        )
        self.lbl_form_pill.pack(side=tk.LEFT, padx=(int(8 * dpi), 0))

        tk.Label(
            info,
            text="B站个人势 · 天使猫猫 · 158cm(含呆毛)",
            font=(THEME["font"], 8),
            fg=THEME["ink_muted"],
            bg=THEME["surface"],
            anchor="w",
        ).pack(fill=tk.X, pady=(int(3 * dpi), int(5 * dpi)))

        self.lbl_live = tk.Label(
            info,
            text="",
            font=(THEME["font"], 8, "bold"),
            fg=THEME["ink_accent"],
            bg=THEME["surface"],
            anchor="w",
            cursor="hand2",
        )
        self.lbl_live.pack(fill=tk.X)
        self.lbl_live.bind("<Button-1>", lambda _e: self.pet.open_live_room())

        self.lbl_weibo = tk.Label(
            info,
            text="",
            font=(THEME["font"], 8),
            fg=THEME["ink_body"],
            bg=THEME["surface"],
            anchor="w",
            cursor="hand2",
            wraplength=int(285 * dpi),
            justify=tk.LEFT,
        )
        self.lbl_weibo.pack(fill=tk.X, pady=(int(3 * dpi), 0))
        self.lbl_weibo.bind("<Button-1>", lambda _e: self.pet.open_weibo_profile())

        # 2. 好感度进度 + 4 格精炼数据指标卡
        card = CardFrame(win, padx=int(15 * dpi), pady=int(13 * dpi))
        card.pack(fill=tk.X, padx=pad_outer, pady=(0, int(10 * dpi)))

        title_row = tk.Frame(card.body, bg=THEME["card"])
        title_row.pack(fill=tk.X)
        self.lbl_title = tk.Label(
            title_row,
            text="",
            font=(THEME["font"], 11, "bold"),
            fg=THEME["ink_accent"],
            bg=THEME["card"],
            anchor="w",
        )
        self.lbl_title.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.lbl_pct = tk.Label(
            title_row,
            text="",
            font=(THEME["font"], 8, "bold"),
            fg=THEME["ink_accent"],
            bg=THEME["accent_soft"],
            padx=int(8 * dpi),
            pady=int(2 * dpi),
        )
        self.lbl_pct.pack(side=tk.RIGHT)

        self.lbl_affection = tk.Label(
            card.body,
            text="",
            font=(THEME["font"], 8),
            fg=THEME["ink_body"],
            bg=THEME["card"],
            anchor="w",
            justify=tk.LEFT,
        )
        self.lbl_affection.pack(fill=tk.X, pady=(int(3 * dpi), int(8 * dpi)))

        self.prog_bar = PillProgressBar(card.body, height=max(14, int(15 * dpi)), width=int(380 * dpi), bg=THEME["card"])
        self.prog_bar.pack(fill=tk.X, pady=(0, int(11 * dpi)))

        # 4 格清爽数据小磁贴（替代密集竖线文字）
        kpi_row = tk.Frame(card.body, bg=THEME["card"])
        kpi_row.pack(fill=tk.X, pady=(0, int(8 * dpi)))
        self._kpi_vals = {}
        kpi_defs = [
            ("companion", "⏱ 陪伴(分)"),
            ("milktea", "🧋 奶茶(杯)"),
            ("headpat", "💕 摸摸头"),
            ("pomodoro", "🍅 专注(次)"),
        ]
        for idx, (k, cap) in enumerate(kpi_defs):
            kpi_row.columnconfigure(idx, weight=1)
            tile = tk.Frame(
                kpi_row,
                bg=THEME["inset"],
                highlightthickness=1,
                highlightbackground=THEME["inset_border"],
                padx=int(6 * dpi),
                pady=int(6 * dpi),
            )
            tile.grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 4, 0 if idx == 3 else 4))
            val_lbl = tk.Label(
                tile,
                text="0",
                font=(THEME["font"], 12, "bold"),
                fg=THEME["ink"],
                bg=THEME["inset"],
            )
            val_lbl.pack()
            tk.Label(
                tile,
                text=cap,
                font=(THEME["font"], 8),
                fg=THEME["ink_muted"],
                bg=THEME["inset"],
            ).pack()
            self._kpi_vals[k] = val_lbl

        self.lbl_stats = tk.Label(
            card.body,
            text="",
            font=(THEME["font"], 8),
            fg=THEME["ink_muted"],
            bg=THEME["card"],
            anchor="w",
            justify=tk.LEFT,
        )
        self.lbl_stats.pack(fill=tk.X)

        # 3. 快捷互动圆角按钮区
        act_card = CardFrame(win, padx=int(15 * dpi), pady=int(12 * dpi))
        act_card.pack(fill=tk.X, padx=pad_outer, pady=(0, int(10 * dpi)))

        tk.Label(
            act_card.body,
            text="✨ 快捷互动",
            font=(THEME["font"], 9, "bold"),
            fg=THEME["ink"],
            bg=THEME["card"],
            anchor="w",
        ).pack(fill=tk.X, pady=(0, int(8 * dpi)))

        grid = tk.Frame(act_card.body, bg=THEME["card"])
        grid.pack(fill=tk.X)

        actions = [
            ("🧋 投喂珍珠奶茶", "soft", lambda: (self.pet.feed_milktea(), self.refresh())),
            ("💕 摸摸头", "soft", lambda: (self.pet.do_headpat(), self.refresh())),
            ("🎮 拿手柄打游戏", "soft", lambda: (self.pet.start_gaming(), self.refresh())),
            ("__EXCLUSIVE__", "primary", lambda: (self.pet.start_exclusive_action(), self.refresh())),
            ("📱 递上番茄小说", "soft", lambda: (self.pet.start_reading(), self.refresh())),
            ("👗 切换造型", "ghost", lambda: (self.pet.toggle_form(), self.refresh())),
            ("😴 哄她打瞌睡", "ghost", lambda: (self.pet.start_sleep(), self.refresh())),
            ("🐾 桌面散步开关", "ghost", lambda: (self.pet.toggle_walk(), self.refresh())),
            ("⬅️ 向左散步", "soft", lambda: (self.pet.start_walk("left"), self.refresh())),
            ("➡️ 向右散步", "soft", lambda: (self.pet.start_walk("right"), self.refresh())),
        ]
        self.btn_exclusive = None
        for idx, (label, variant, cmd) in enumerate(actions):
            r, c = divmod(idx, 2)
            disp = label
            if label == "__EXCLUSIVE__":
                ex_meta = EXCLUSIVE_ACTION_INFO.get(
                    self.pet.save_data.get("form", "angel"), EXCLUSIVE_ACTION_INFO["angel"]
                )
                disp = ex_meta["short_label"]
            b = PillButton(
                grid,
                text=disp,
                command=cmd,
                variant=variant,
                font_size=9,
                bold=True,
                padx=int(10 * dpi),
                pady=int(7 * dpi),
                radius=10,
                parent_bg=THEME["card"],
            )
            b.grid(row=r, column=c, sticky="ew", padx=4, pady=4)
            if label == "__EXCLUSIVE__":
                self.btn_exclusive = b
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

        # 静默模式勾选栏（禁言 + 完全禁言 + 禁动作）
        quiet_bar = tk.Frame(
            act_card.body,
            bg=THEME["inset"],
            highlightthickness=1,
            highlightbackground=THEME["inset_border"],
            padx=int(10 * dpi),
            pady=int(7 * dpi),
        )
        quiet_bar.pack(fill=tk.X, pady=(int(8 * dpi), 0))
        tk.Label(
            quiet_bar,
            text="🤫 静默模式",
            font=(THEME["font"], 9, "bold"),
            fg=THEME["ink"],
            bg=THEME["inset"],
            anchor="w",
        ).pack(fill=tk.X, pady=(0, int(4 * dpi)))
        quiet_checks = tk.Frame(quiet_bar, bg=THEME["inset"])
        quiet_checks.pack(fill=tk.X)
        self.var_quiet_mute = tk.BooleanVar(value=self.pet.is_proactive_muted())
        self.var_quiet_full_mute = tk.BooleanVar(value=self.pet.is_full_muted())
        self.var_quiet_no_action = tk.BooleanVar(value=self.pet.is_actions_disabled())
        for idx, (txt, var, cmd) in enumerate(
            [
                ("🔇 禁言(不主动)", self.var_quiet_mute, lambda: self.pet.set_quiet_mute_speech(bool(self.var_quiet_mute.get()))),
                ("🔕 完全禁言(无气泡)", self.var_quiet_full_mute, lambda: self.pet.set_quiet_full_mute(bool(self.var_quiet_full_mute.get()))),
                ("🧍 禁动作(仅手动)", self.var_quiet_no_action, lambda: self.pet.set_quiet_disable_actions(bool(self.var_quiet_no_action.get()))),
            ]
        ):
            quiet_checks.columnconfigure(idx, weight=1)
            tk.Checkbutton(
                quiet_checks,
                text=txt,
                variable=var,
                command=cmd,
                bg=THEME["inset"],
                fg=THEME["ink_body"],
                activebackground=THEME["inset"],
                activeforeground=THEME["ink"],
                selectcolor="#FFFFFF",
                font=(THEME["font"], 8),
                cursor="hand2",
                highlightthickness=0,
                bd=0,
                anchor="w",
            ).grid(row=0, column=idx, sticky="w", padx=(0 if idx == 0 else int(4 * dpi), 0))

        # 4. 伴侣小工具 & 微博快捷入口卡片
        tools_card = CardFrame(win, padx=int(15 * dpi), pady=int(11 * dpi))
        tools_card.pack(fill=tk.X, padx=pad_outer, pady=(0, int(8 * dpi)))

        self.lbl_tools = tk.Label(
            tools_card.body,
            text="",
            font=(THEME["font"], 8),
            fg=THEME["ink_muted"],
            bg=THEME["card"],
            anchor="w",
        )
        self.lbl_tools.pack(fill=tk.X, pady=(0, int(8 * dpi)))

        tool_btns = tk.Frame(tools_card.body, bg=THEME["card"])
        tool_btns.pack(fill=tk.X)
        for i in range(4):
            tool_btns.columnconfigure(i, weight=1)
        tool_specs = [
            ("💬 AI 聊天", "primary", self.pet.ai_chat.show),
            ("⏰ 提醒专注", "soft", self.pet.reminders.show),
            ("📝 桌面便签", "soft", self.pet.notes.show),
            ("🎵 声音按钮", "ghost", self.pet.soundboard.show),
        ]
        for idx, (lbl, var, cmd) in enumerate(tool_specs):
            PillButton(
                tool_btns,
                text=lbl,
                command=cmd,
                variant=var,
                font_size=9,
                bold=True,
                padx=int(6 * dpi),
                pady=int(6 * dpi),
                radius=9,
                parent_bg=THEME["card"],
            ).grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 3, 0 if idx == 3 else 3))

        game_btns = tk.Frame(tools_card.body, bg=THEME["card"])
        game_btns.pack(fill=tk.X, pady=(int(7 * dpi), 0))
        game_btns.columnconfigure(0, weight=1)
        game_btns.columnconfigure(1, weight=1)
        PillButton(
            game_btns,
            text="💣 扫雷 (初/中/高)",
            command=self.pet.minesweeper.show,
            variant="soft",
            font_size=9,
            bold=True,
            padx=int(6 * dpi),
            pady=int(6 * dpi),
            radius=9,
            parent_bg=THEME["card"],
        ).grid(row=0, column=0, sticky="ew", padx=(0, 3))
        PillButton(
            game_btns,
            text="⚫⚪ 五子棋",
            command=self.pet.gomoku.show,
            variant="soft",
            font_size=9,
            bold=True,
            padx=int(6 * dpi),
            pady=int(6 * dpi),
            radius=9,
            parent_bg=THEME["card"],
        ).grid(row=0, column=1, sticky="ew", padx=(3, 0))

        weibo_btns = tk.Frame(tools_card.body, bg=THEME["card"])
        weibo_btns.pack(fill=tk.X, pady=(int(7 * dpi), 0))
        for i in range(3):
            weibo_btns.columnconfigure(i, weight=1)
        wb_specs = [
            ("🐦 跳转微博", "warm", self.pet.open_weibo_profile),
            ("🔍 查最新微博", "soft", self.pet.manual_check_weibo),
            ("📱 扫码登录", "ghost", self.pet.weibo_settings.show),
        ]
        for idx, (lbl, var, cmd) in enumerate(wb_specs):
            PillButton(
                weibo_btns,
                text=lbl,
                command=cmd,
                variant=var,
                font_size=9,
                bold=(idx == 0),
                padx=int(6 * dpi),
                pady=int(6 * dpi),
                radius=9,
                parent_bg=THEME["card"],
            ).grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 3, 0 if idx == 2 else 3))

        update_row = tk.Frame(tools_card.body, bg=THEME["card"])
        update_row.pack(fill=tk.X, pady=(int(7 * dpi), 0))
        PillButton(
            update_row,
            text=f"🔄 检查更新 (当前 v{APP_VERSION})",
            command=self.pet.manual_check_update,
            variant="soft",
            font_size=9,
            bold=True,
            padx=int(8 * dpi),
            pady=int(6 * dpi),
            radius=9,
            parent_bg=THEME["card"],
        ).pack(fill=tk.X)

        tk.Label(
            win,
            text="单击摸摸头听曼波 · 双击弹出空白聊天气泡和 AI 对话",
            font=(THEME["font"], 8),
            fg=THEME["ink_muted"],
            bg=THEME["bg"],
        ).pack(side=tk.BOTTOM, pady=(int(2 * dpi), int(12 * dpi)), padx=pad_outer)

        self.refresh()
        win.update_idletasks()
        wl, wt, wr, wb = get_work_area()
        max_w = max(440, wr - wl - 48)
        max_h = max(440, wb - wt - 48)
        fit_w = min(max_w, max(int(470 * dpi), win.winfo_reqwidth() + int(20 * dpi)))
        fit_h = min(max_h, win.winfo_reqheight() + int(14 * dpi))
        win.minsize(min(fit_w, int(440 * dpi)), min(fit_h, int(500 * dpi)))
        cx = wl + (wr - wl - fit_w) // 2
        cy = wt + (wb - wt - fit_h) // 2
        win.geometry(f"{fit_w}x{fit_h}+{cx}+{cy}")
        if self.prog_bar:
            self.prog_bar.redraw()

    def refresh(self):
        if not (self.win and tk.Toplevel.winfo_exists(self.win)):
            return
        self.pet._ensure_daily_reset()
        data = self.pet.save_data
        aff = data["affection"]
        (req, title, desc), next_req = get_title_info(aff)

        self.lbl_title.config(text=f"🏅 {title}")
        if next_req is not None:
            self.lbl_affection.config(text=f"好感度 {aff} / {next_req}  ·  “{desc}”")
            ratio = min(1.0, max(0.0, (aff - req) / max(1, next_req - req)))
            if self.lbl_pct:
                self.lbl_pct.config(text=f"{int(round(ratio * 100))}%")
        else:
            self.lbl_affection.config(text=f"好感度 {aff}（已满级） ·  “{desc}”")
            ratio = 1.0
            if self.lbl_pct:
                self.lbl_pct.config(text="MAX")

        if self.prog_bar:
            self.prog_bar.set_ratio(ratio)

        form_map = {
            "angel": ("天使猫猫 · 日常", "idle"),
            "subculture": ("亚文化猫耳帽", "subculture"),
            "gunner": ("冷酷枪女", "gunner"),
        }
        cur_form = data.get("form", "angel")
        if cur_form == "hooded":
            cur_form = "subculture"
        form_name, avatar_key = form_map.get(cur_form, ("天使猫猫 · 日常", "idle"))
        if self.lbl_form_pill and tk.Label.winfo_exists(self.lbl_form_pill):
            self.lbl_form_pill.config(text=form_name)
        if self.btn_exclusive and tk.Canvas.winfo_exists(self.btn_exclusive):
            ex_meta = EXCLUSIVE_ACTION_INFO.get(cur_form, EXCLUSIVE_ACTION_INFO["angel"])
            self.btn_exclusive.config(text=ex_meta["short_label"])
        if self.var_quiet_mute is not None:
            self.var_quiet_mute.set(self.pet.is_proactive_muted())
        if self.var_quiet_full_mute is not None:
            self.var_quiet_full_mute.set(self.pet.is_full_muted())
        if self.var_quiet_no_action is not None:
            self.var_quiet_no_action.set(self.pet.is_actions_disabled())
        if self.lbl_avatar and tk.Label.winfo_exists(self.lbl_avatar):
            try:
                src_img = self.pet.base_images.get(avatar_key, self.pet.base_images["idle"]).copy()
                src_img.thumbnail((self._thumb_sz, self._thumb_sz), Image.Resampling.LANCZOS)
                self.preview_photo = ImageTk.PhotoImage(src_img)
                self.lbl_avatar.config(image=self.preview_photo)
            except Exception:
                pass

        if self.lbl_live:
            if self.pet.live_monitor.is_live:
                t = self.pet.live_monitor.live_title or "直播中"
                self.lbl_live.config(text=f"🔴 直播中：《{t}》 →", fg=THEME["live_fg"])
            else:
                self.lbl_live.config(text="📺 B站直播间 (25252667) · 暂未开播 →", fg=THEME["ink_muted"])

        if self.lbl_weibo:
            last_wb_text = str(data.get("last_weibo_text", "")).strip()
            if last_wb_text:
                short_wb = format_weibo_snippet(last_wb_text, max_len=28)
                self.lbl_weibo.config(text=f"🐦 最新微博：{short_wb}", fg=THEME["warm_fg"])
            elif not self.pet.weibo_monitor.config.is_logged_in():
                self.lbl_weibo.config(text="🐦 小只芋微博 · 扫码登录即可自动推送动态 →", fg=THEME["ink_muted"])
            else:
                self.lbl_weibo.config(text="🐦 小只芋微博主页 · 每小时检测动态 →", fg=THEME["warm_fg"])

        if self._kpi_vals:
            self._kpi_vals["companion"].config(text=str(data["companion_minutes"]))
            self._kpi_vals["milktea"].config(text=str(data["milktea_count"]))
            self._kpi_vals["headpat"].config(text=str(data["headpat_count"]))
            self._kpi_vals["pomodoro"].config(text=str(data["pomodoro_count"]))

        rem_tea = max(0, DAILY_MILKTEA_LIMIT - data["daily_milktea"])
        rem_pat = max(0, DAILY_HEADPAT_LIMIT - data["daily_headpat"])
        clip_cnt = self.pet.audio.count_soundboard_clips()
        self.lbl_stats.config(
            text=(
                f"今日好感余量：奶茶 {rem_tea}/{DAILY_MILKTEA_LIMIT} · "
                f"摸头 {rem_pat}/{DAILY_HEADPAT_LIMIT}   |   "
                f"🎵 声音素材 {clip_cnt} 条"
            )
        )

        if self.lbl_tools:
            hyd = int(data.get("hydration_minutes", 45))
            hyd_txt = f"每 {hyd} 分钟提醒喝水" if hyd > 0 else "喝水提醒已关"
            if self.pet.pomodoro_remaining > 0:
                mm, ss = divmod(self.pet.pomodoro_remaining, 60)
                t_name = "🍅 番茄钟" if self.pet.active_timer_kind == "pomodoro" else f"⏳ {self.pet.active_timer_label}"
                self.lbl_tools.config(text=f"{t_name} 剩余 {mm:02d}:{ss:02d}   ·   💧 {hyd_txt}")
            else:
                self.lbl_tools.config(text=f"💧 {hyd_txt}   ·   随时开启番茄钟、倒计时或便签")


class XiaozhiyuPet:
    """小只芋桌面宠物主控制器"""

    def __init__(self, enable_tray: bool = True, enable_network: bool = True):
        self.app_dir = APP_DIR
        self.data_dir = DATA_DIR
        self._ui_queue: "queue.Queue[Callable[[], None]]" = queue.Queue()
        self.root = tk.Tk()
        self.root.title("小只芋桌宠")
        self.root.overrideredirect(True)
        self.root.attributes("-transparentcolor", TRANSPARENT_KEY)
        self.root.configure(bg=TRANSPARENT_KEY)
        apply_ttk_theme(self.root)

        self.save_data = self._load_save()
        self.root.attributes("-topmost", self.save_data["topmost"])

        # 音频管理器（可扩展声音按钮板 + 退出语音 + 轻柔提示音）
        self.audio = AudioManager(
            self.app_dir,
            volume=self.save_data.get("audio_volume", 70),
            enabled=self.save_data.get("audio_enabled", True),
            bundle_dir=BUNDLE_DIR,
        )

        # 加载 7 套高分辨率透明 PNG
        self.base_images: Dict[str, Image.Image] = {}
        self.live2d_sequences: Dict[str, List[Image.Image]] = {}
        self._load_assets()

        self.sprite_cache: Dict[Tuple[str, bool, str, int], ImageTk.PhotoImage] = {}
        self.current_photo: Optional[ImageTk.PhotoImage] = None
        self.live2d_tick: int = 0

        self.scale: float = float(self.save_data["scale"])
        self.win_w = 0
        self.win_h = 0
        self.canvas = tk.Canvas(
            self.root,
            bg=TRANSPARENT_KEY,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.sprite_item = self.canvas.create_image(0, 0, anchor="center")

        self._rebuild_scale_metrics()

        # 初始位置
        wl, wt, wr, wb = get_work_area()
        init_x = self.save_data.get("x")
        init_y = self.save_data.get("y")
        if init_x is None or init_y is None:
            init_x = wr - self.win_w - 60
            init_y = wb - self.win_h
        else:
            init_x = max(wl, min(wr - self.win_w, int(init_x)))
            init_y = max(wt, min(wb - self.win_h, int(init_y)))

        self.x: float = float(init_x)
        self.y: float = float(init_y)
        self.target_x: float = float(init_x)
        self.target_y: float = float(init_y)
        self.vx: float = 0.0
        self.vy: float = 0.0
        self.facing_left: bool = False

        # 状态机与显隐/免打扰状态
        self.state: str = "idle"
        self.state_until: float = time.time() + random.uniform(12.0, 18.0)
        self.walk_enabled: bool = True
        self.anim_tick: int = 0
        self.bounce_ticks: int = 0
        self.swing_angle: float = 0.0
        self.user_hidden: bool = False
        self.hidden_by_fullscreen: bool = False
        self.click_through: bool = bool(self.save_data.get("click_through", False))
        self.is_quitting: bool = False
        self.last_active_window_title: str = ""

        # 飞碟入场 / 退场动画运动参数
        self.ufo_start_time: float = 0.0
        self.ufo_from_x: float = float(init_x)
        self.ufo_from_y: float = float(init_y)
        self.ufo_to_x: float = float(init_x)
        self.ufo_to_y: float = float(init_y)
        self.ufo_tilt: float = 0.0
        self.ufo_depart_min_end: float = 0.0
        self._startup_done: bool = False

        # 拖拽与点击定位
        self.dragging: bool = False
        self.turn_ticks: int = 0
        self.turn_from_facing_left: bool = False
        self.press_root_x: int = 0
        self.press_root_y: int = 0
        self.press_canvas_x: int = 0
        self.press_canvas_y: int = 0
        self.press_win_x: float = 0.0
        self.press_win_y: float = 0.0
        self.last_drag_x: int = 0
        self.click_timer: Optional[str] = None

        # 粒子、计时器与头顶徽章
        self.particles: List[Particle] = []
        self.pomodoro_remaining: int = 0
        self.active_timer_kind: str = "pomodoro"  # "pomodoro" or "custom"
        self.active_timer_label: str = "专注"
        self.pomodoro_timer_id: Optional[str] = None
        self.hydration_timer_id: Optional[str] = None
        self.pomo_badge_bg: Optional[int] = None
        self.pomo_badge_txt: Optional[int] = None
        self.live_badge_bg: Optional[int] = None
        self.live_badge_dot: Optional[int] = None
        self.live_badge_txt: Optional[int] = None

        # 气泡与子窗口
        self.bubble = SpeechBubble(self.root)
        self.notes = StickyNotesWindow(self)
        self.reminders = ReminderCenterWindow(self)
        self.ai_chat = AIChatWindow(self)
        self.soundboard = SoundboardWindow(self)
        self.minesweeper = MinesweeperWindow(self)
        self.gomoku = GomokuWindow(self)
        self.profile = ProfileWindow(self)

        # B站实时开播监测器
        self.live_monitor = BilibiliLiveMonitor(
            dispatch=self._dispatch_ui,
            on_status_update=self._on_live_status_update,
            on_late_egg=self._on_late_stream_egg,
        )

        # 微博动态每小时监测器 + 设置窗口
        self.weibo_monitor = WeiboMonitor(
            config_path=WEIBO_CONFIG_PATH,
            dispatch=self._dispatch_ui,
            on_result=self._on_weibo_result,
        )
        self.weibo_settings = WeiboSettingsDialog(self)

        # 系统托盘图标
        self.updater = PetUpdater(
            root=self.root,
            app_dir=self.app_dir,
            data_dir=DATA_DIR,
            dispatch=self._dispatch_ui,
            say=self.say,
            on_quit_for_update=self._quit_for_update,
        )

        self.tray: Optional[TrayController] = None
        if enable_tray:
            self.tray = TrayController(
                icon_image=self.base_images["idle"],
                dispatch=self._dispatch_ui,
                on_toggle_visible=self.toggle_visibility,
                on_toggle_click_through=self.toggle_click_through,
                on_open_ai_chat=self.ai_chat.show,
                on_open_profile=self.profile.show,
                on_open_notes=self.notes.show,
                on_open_reminders=self.reminders.show,
                on_open_live=self.open_live_room,
                on_open_space=self.open_bilibili_space,
                on_open_weibo=self.open_weibo_profile,
                on_open_soundboard=self.soundboard.show,
                on_toggle_quiet_mute=self.toggle_quiet_mute_speech,
                on_toggle_quiet_full_mute=self.toggle_quiet_full_mute,
                on_toggle_quiet_no_action=self.toggle_quiet_disable_actions,
                on_toggle_autostart=self.toggle_autostart,
                on_quit=self.quit_app,
                get_state=lambda: {
                    "visible": not self.user_hidden,
                    "click_through": self.click_through,
                    "is_live": self.live_monitor.is_live,
                    "autostart": get_autostart_enabled(),
                    "quiet_mute_speech": self.is_proactive_muted(),
                    "quiet_full_mute": self.is_full_muted(),
                    "quiet_disable_actions": self.is_actions_disabled(),
                },
            )
            self.tray.start()

        self.menu: Optional[tk.Menu] = None
        self._menu_vars: List[tk.Variable] = []
        self._bind_events()
        self._apply_geometry()

        # 应用保存的鼠标穿透状态（需等窗口映射后生效）
        if self.click_through:
            self.root.after(200, lambda: self._apply_click_through(True))

        # 启动时：若开启「静默禁动作」，静静停在原位；否则播放外星飞碟空降登场动画
        if self.is_actions_disabled():
            self._startup_done = True
            self.state = "idle"
            self.state_until = time.time() + 18.0
            self.root.after(350, self._startup_greeting)
        else:
            self.start_ufo_arrive(is_startup=True)
        self._schedule_next_tick()
        self._schedule_chatter()
        self.root.after(COMPANION_INTERVAL_MS, self._companion_affection_tick)
        self._schedule_hydration()
        self.root.after(15_000, self._scheduled_reminder_tick)
        self.root.after(FULLSCREEN_CHECK_MS, self._fullscreen_check_loop)
        if enable_network:
            self.root.after(3000, self._live_poll_loop)
            self.root.after(10_000, self._weibo_startup_sync)
            self.root.after(WEIBO_POLL_INTERVAL_MS, self._weibo_poll_loop)
            self.root.after(12_000, lambda: self.updater.check_async(manual=False))
            self.root.after(UPDATE_POLL_INTERVAL_MS, self._update_poll_loop)

    def manual_check_update(self):
        self.updater.check_async(manual=True)

    def _update_poll_loop(self):
        if self.is_quitting:
            return
        self.updater.check_async(manual=False)
        self.root.after(UPDATE_POLL_INTERVAL_MS, self._update_poll_loop)

    def _dispatch_ui(self, fn: Callable):
        self._ui_queue.put(fn)
        try:
            self.root.after(0, self._drain_ui_queue)
        except Exception:
            pass

    def _drain_ui_queue(self):
        while True:
            try:
                fn = self._ui_queue.get_nowait()
            except queue.Empty:
                break
            try:
                fn()
            except Exception:
                pass

    def _today_str(self) -> str:
        return datetime.date.today().isoformat()

    def _ensure_daily_reset(self):
        today = self._today_str()
        if self.save_data.get("daily_date") != today:
            self.save_data["daily_date"] = today
            self.save_data["daily_milktea"] = 0
            self.save_data["daily_cake"] = 0
            self.save_data["daily_headpat"] = 0
            self.save_data["daily_ai_chat"] = 0
            self.save_data["daily_game_win"] = 0

    def _startup_greeting(self):
        if self.user_hidden or self.hidden_by_fullscreen or self.is_quiet_muted():
            return
        special = get_special_day_info()
        if special:
            self.say(get_startup_greeting(), duration_ms=6500, proactive=True)
            if not self.is_actions_disabled():
                self.spawn_particles(["🎂", "🎉", "♥", "✦"], "#FF6B9D", count=10)
        else:
            # 启动落地后随机融合外星飞碟空降问候与时间段问候
            msg = random.choice(UFO_ARRIVE_QUOTES) if random.random() < 0.65 else get_startup_greeting()
            self.say(msg, duration_ms=5200, proactive=True)
        self.audio.play_event("startup")

    def start_ufo_arrive(self, is_startup: bool = False):
        """启动或手动重播：小只芋驾驶外星飞碟从天而降空降桌面"""
        if self.is_quitting:
            return
        wl, wt, wr, wb = get_work_area()
        self.target_x = max(wl, min(wr - self.win_w, self.x))
        self.target_y = max(wt, min(wb - self.win_h, self.y))

        # 从目标落点斜上方屏幕外俯冲入场
        mid_x = (wl + wr) / 2.0
        if self.target_x >= mid_x:
            start_x = max(wl - self.win_w * 0.3, self.target_x - 520)
            self.facing_left = False
        else:
            start_x = min(wr - self.win_w * 0.7, self.target_x + 520)
            self.facing_left = True
        start_y = float(wt - self.win_h - 16)

        self.ufo_from_x = float(start_x)
        self.ufo_from_y = float(start_y)
        self.ufo_to_x = float(self.target_x)
        self.ufo_to_y = float(self.target_y)
        self.x = self.ufo_from_x
        self.y = self.ufo_from_y
        self.ufo_start_time = time.time()
        self.ufo_tilt = 0.0
        self._startup_done = not is_startup
        self.state = "ufo_arrive"
        self.bubble.hide()
        self._apply_geometry()

    def _companion_affection_tick(self):
        self._ensure_daily_reset()
        self.save_data["companion_minutes"] += 1
        self._add_affection(COMPANION_AFFECTION, proactive=True)
        if not self.user_hidden and not self.hidden_by_fullscreen and not self.is_actions_disabled():
            self.spawn_particles(["♡"], "#F582A7", count=1)
        self._save_progress()
        self.profile.refresh()
        self.root.after(COMPANION_INTERVAL_MS, self._companion_affection_tick)

    def _load_save(self) -> dict:
        defaults = {
            "affection": 0,
            "companion_minutes": 0,
            "milktea_count": 0,
            "cake_count": 0,
            "headpat_count": 0,
            "pomodoro_count": 0,
            "daily_date": self._today_str(),
            "daily_milktea": 0,
            "daily_cake": 0,
            "daily_headpat": 0,
            "daily_ai_chat": 0,
            "daily_game_win": 0,
            "minesweeper_best": {},
            "gomoku_wins": 0,
            "gomoku_losses": 0,
            "form": "angel",  # "angel", "subculture", "gunner"
            "scale": 1.0,
            "gravity": True,
            "topmost": True,
            "chatter_mode": "occasional",  # "active", "occasional", "off"
            "quiet_mute_speech": False,
            "quiet_full_mute": False,
            "quiet_disable_actions": False,
            "fullscreen_autohide": True,
            "click_through": False,
            "live_monitor": True,
            "hydration_minutes": 45,
            "scheduled_reminders": [],
            "audio_enabled": True,
            "audio_volume": 70,
            "last_weibo_id": "",
            "last_weibo_text": "",
            "last_weibo_time": "",
            "last_weibo_url": "",
            "weibo_nolive_checked_date": "",
            "streamed_today_date": "",
            "x": None,
            "y": None,
        }
        if SAVE_PATH.exists():
            try:
                loaded = json.loads(SAVE_PATH.read_text(encoding="utf-8"))
                # 平滑迁移旧版 silent 字段到三档 chatter_mode
                if "chatter_mode" not in loaded and "silent" in loaded:
                    loaded["chatter_mode"] = "off" if loaded.get("silent") else "occasional"
                defaults.update(loaded)
            except Exception:
                pass
        if defaults.get("form") == "hooded":
            defaults["form"] = "subculture"
        elif defaults.get("form") not in ("angel", "subculture", "gunner"):
            defaults["form"] = "angel"
        if defaults.get("daily_date") != self._today_str():
            defaults["daily_date"] = self._today_str()
            defaults["daily_milktea"] = 0
            defaults["daily_cake"] = 0
            defaults["daily_headpat"] = 0
            defaults["daily_ai_chat"] = 0
            defaults["daily_game_win"] = 0
        return defaults

    def _save_progress(self):
        self.save_data["x"] = int(self.x)
        self.save_data["y"] = int(self.y)
        self.save_data["scale"] = self.scale
        try:
            SAVE_PATH.write_text(
                json.dumps(self.save_data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def _load_assets(self):
        required_names = [
            "idle",
            "subculture",
            "gunner",
            "milktea",
            "reading",
            "sleepy",
            "grabbed",
            "ufo",
            "gaming",
            "win",
            "lose",
            "exclusive_angel",
            "exclusive_subculture",
            "exclusive_gunner",
        ]
        for name in required_names:
            p = ASSETS_DIR / f"{name}.png"
            if p.exists():
                self.base_images[name] = Image.open(p).convert("RGBA")
            elif name in ("win", "lose"):
                self.base_images[name] = self.base_images.get("idle", Image.new("RGBA", (320, 320), (0, 0, 0, 0))).copy()
            else:
                fallback = Image.new("RGBA", (320, 320), (0, 0, 0, 0))
                d = ImageDraw.Draw(fallback)
                d.ellipse([60, 60, 260, 260], fill=(255, 192, 212, 255), outline=(74, 37, 53, 255), width=6)
                self.base_images[name] = fallback

        # 各服装专属动作立绘（存在则自动启用，未生成时自动回退到基础动作立绘）
        for action in ("grabbed", "milktea", "reading", "sleepy", "ufo", "gaming", "win", "lose"):
            for form in ("subculture", "gunner"):
                variant = f"{action}_{form}"
                p = ASSETS_DIR / f"{variant}.png"
                if p.exists():
                    self.base_images[variant] = Image.open(p).convert("RGBA")

        # 8 帧流畅左右交替散步精灵表（3 套服装各自独立）
        self.walk_frame_counts: Dict[str, int] = {}
        walk_sheets = {
            "angel": ASSETS_DIR / "walk_sheet.png",
            "subculture": ASSETS_DIR / "walk_sheet_subculture.png",
            "gunner": ASSETS_DIR / "walk_sheet_gunner.png",
        }
        for form, sheet_path in walk_sheets.items():
            if sheet_path.exists():
                sheet = Image.open(sheet_path).convert("RGBA")
                fh = sheet.height
                n_frames = max(1, sheet.width // fh)
                for idx in range(n_frames):
                    frame = sheet.crop((idx * fh, 0, (idx + 1) * fh, fh))
                    self.base_images[f"walk_{form}_{idx}"] = frame
                self.walk_frame_counts[form] = n_frames

        # 2.0 24 FPS 原生透明 Live2D 动图序列（待机 / 专属招牌动作 / 拿手柄打游戏）
        live2d_dir = ASSETS_DIR / "live2d"
        self.live2d_sequences.clear()
        if live2d_dir.exists():
            for webp_path in sorted(live2d_dir.glob("*.webp")):
                try:
                    with Image.open(webp_path) as im:
                        frames = [fr.convert("RGBA") for fr in ImageSequence.Iterator(im)]
                    if frames:
                        self.live2d_sequences[webp_path.stem] = frames
                except Exception:
                    pass

    def _rebuild_scale_metrics(self):
        self.sprite_cache.clear()
        s = self.scale
        self.sprite_px = int(round(BASE_SPRITE_SIZE * s))
        self.pad_x = int(round(CANVAS_PAD_X * s))
        self.pad_top = int(round(CANVAS_PAD_TOP * s))
        self.pad_bottom = int(round(CANVAS_PAD_BOTTOM * s))
        self.win_w = self.sprite_px + self.pad_x * 2
        self.win_h = self.sprite_px + self.pad_top + self.pad_bottom
        self.canvas.configure(width=self.win_w, height=self.win_h)
        self.canvas.coords(
            self.sprite_item,
            self.win_w // 2,
            self.pad_top + self.sprite_px // 2,
        )

    def _get_action_sprite_key(self, action: str) -> str:
        """按当前所穿服装返回对应动作立绘，确保所有动画与当前造型一致"""
        form = self.save_data.get("form", "angel")
        if form != "angel":
            variant = f"{action}_{form}"
            if variant in self.base_images:
                return variant
        return action if action in self.base_images else "idle"

    def _get_grabbed_sprite_key(self) -> str:
        """按当前所穿服装返回对应的被拎起/下落立绘，保证拖拽不串造型"""
        return self._get_action_sprite_key("grabbed")

    def _get_walk_sprite_key(self, phase: int) -> str:
        """按当前造型返回 8 帧左右交替散步循环的对应帧"""
        form = self.save_data.get("form", "angel")
        if form == "hooded":
            form = "subculture"
        count = self.walk_frame_counts.get(form, 0)
        if count > 0:
            key = f"walk_{form}_{phase % count}"
            if key in self.base_images:
                return key
        if form in ("subculture", "gunner") and form in self.base_images:
            return form
        return "idle"

    def _get_front_idle_key(self) -> str:
        """返回当前服装的正面待机立绘（用于待机回退及转身过渡中间帧）"""
        form = self.save_data.get("form", "angel")
        if form == "gunner" and "gunner" in self.base_images:
            return "gunner"
        if form in ("subculture", "hooded") and "subculture" in self.base_images:
            return "subculture"
        return "idle"

    def _get_live2d_key(self) -> Optional[str]:
        """若当前状态与造型拥有 24 FPS Live2D 动图序列，返回对应键名"""
        form = self.save_data.get("form", "angel")
        if form == "hooded":
            form = "subculture"
        if form not in ("angel", "subculture", "gunner"):
            form = "angel"
        if self.state in ("idle", "exclusive", "gaming", "walk"):
            seq_key = f"{self.state}_{form}"
            if seq_key in self.live2d_sequences:
                return seq_key
        return None

    def _get_live2d_photo(self, seq_key: str, facing_left: bool, frame_idx: int) -> ImageTk.PhotoImage:
        cache_key = (f"l2d:{seq_key}", facing_left, "live2d", frame_idx)
        if cache_key in self.sprite_cache:
            return self.sprite_cache[cache_key]

        frames = self.live2d_sequences[seq_key]
        base = frames[frame_idx % len(frames)]
        if facing_left:
            base = base.transpose(Image.Transpose.FLIP_LEFT_RIGHT)

        sz = self.sprite_px
        scale_ratio = sz / 320.0
        tw = max(1, int(round(base.width * scale_ratio)))
        th = max(1, int(round(base.height * scale_ratio)))
        cw = max(sz + 32, tw + 16)
        ch = max(sz + 32, th + 16)
        frame_canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        img = base.resize((tw, th), Image.Resampling.LANCZOS)
        px = (cw - tw) // 2
        # 保持与 320x320 待机动图完全一致的脚底基准线，避免切到专属动作时人物缩放或跳位
        py = max(0, min(ch - th, ch // 2 + sz // 2 + 4 - th))
        frame_canvas.alpha_composite(img, (px, py))

        photo = rgba_to_colorkey_photo(frame_canvas)
        self.sprite_cache[cache_key] = photo
        return photo

    def _trigger_turn(self, new_facing_left: Optional[bool] = None):
        """触发丝滑转身过渡动画（经过正面微停再转向新方向，避免生硬瞬间镜像）"""
        self.turn_from_facing_left = self.facing_left
        if new_facing_left is not None:
            self.facing_left = new_facing_left
        self.turn_ticks = 5

    def _get_sprite_key(self) -> str:
        if self.state in ("ufo_arrive", "ufo_depart"):
            return self._get_action_sprite_key("ufo")
        if self.state == "walk":
            form = self.save_data.get("form", "angel")
            if form == "hooded":
                form = "subculture"
            n_walk = max(1, self.walk_frame_counts.get(form, 8))
            phase = (self.anim_tick // 3) % n_walk
            return self._get_walk_sprite_key(phase)
        if self.state == "idle":
            return self._get_front_idle_key()
        if self.state == "exclusive":
            form = self.save_data.get("form", "angel")
            if form == "hooded":
                form = "subculture"
            ex_key = f"exclusive_{form}"
            return ex_key if ex_key in self.base_images else self._get_front_idle_key()
        if self.state in ("grabbed", "fall"):
            return self._get_action_sprite_key("grabbed")
        if self.state in ("milktea", "reading", "sleepy", "gaming", "win", "lose"):
            return self._get_action_sprite_key(self.state)
        return self.state if self.state in self.base_images else "idle"

    def _get_animated_photo(self, sprite_name: str, facing_left: bool, mode: str, phase: int) -> ImageTk.PhotoImage:
        key = (sprite_name, facing_left, mode, phase)
        if key in self.sprite_cache:
            return self.sprite_cache[key]

        base = self.base_images[sprite_name]
        if facing_left:
            base = base.transpose(Image.Transpose.FLIP_LEFT_RIGHT)

        sz = self.sprite_px
        frame_canvas = Image.new("RGBA", (sz + 32, sz + 32), (0, 0, 0, 0))
        cw, ch = frame_canvas.size

        sx, sy, angle, dy = 1.0, 1.0, 0.0, 0
        if mode == "breathe":
            t = math.sin((phase / 8.0) * math.tau)
            sy = 1.0 + 0.022 * t
            sx = 1.0 - 0.012 * t
        elif mode == "sleep":
            t = math.sin((phase / 8.0) * math.tau)
            sy = 1.0 + 0.028 * t
            sx = 1.0 - 0.015 * t
        elif mode == "win":
            # 胜利开心欢呼：轻快蹦跳 + 微微左右摇摆
            t = (phase / 8.0) * math.tau
            hop = abs(math.sin(t))
            dy = -int(round(hop * 9 * self.scale))
            sy = 1.0 + 0.032 * hop
            sx = 1.0 - 0.018 * hop
            angle = math.sin(t) * 3.8
        elif mode == "lose":
            # 委屈气鼓鼓/炸毛：轻微颤抖 + 低气压微蹲叹气
            t = (phase / 8.0) * math.tau
            shiver = math.sin(t * 2.0)
            sy = 0.985 + 0.015 * math.sin(t)
            sx = 1.015 - 0.012 * math.sin(t)
            angle = shiver * 1.8
            dy = int(round((1.0 - math.sin(t)) * 1.8 * self.scale))
        elif mode == "walk":
            if sprite_name.startswith("walk_"):
                # 8 帧精灵表已内置双腿交替、自然起伏与摆尾动画，直接锐利呈现避免二次旋转模糊
                pass
            else:
                t = (phase / 8.0) * math.tau
                hop = abs(math.sin(t))
                dy = -int(round(hop * 10 * self.scale))
                forward_lean = -2.2 if not facing_left else 2.2
                angle = forward_lean + math.sin(t) * 2.6
                sy = 1.0 + 0.030 * hop
                sx = 1.0 - 0.018 * hop
        elif mode == "bounce":
            vals = [(1.08, 0.90, 0), (0.94, 1.09, -10), (1.04, 0.96, -3), (0.98, 1.03, -1), (1.01, 0.99, 0), (1.0, 1.0, 0)]
            sx, sy, raw_dy = vals[min(phase, len(vals) - 1)]
            dy = int(round(raw_dy * self.scale))
        elif mode == "turn":
            vals = [(0.82, 1.03, -2), (0.88, 1.04, -4), (0.95, 1.02, -3), (0.86, 1.03, -2), (0.96, 1.01, 0)]
            sx, sy, raw_dy = vals[min(phase, len(vals) - 1)]
            dy = int(round(raw_dy * self.scale))
        elif mode == "swing":
            angle = (phase - 3) * 4.0

        tw = max(16, int(round(sz * sx)))
        th = max(16, int(round(sz * sy)))
        img = base.resize((tw, th), Image.Resampling.LANCZOS)
        if abs(angle) > 0.2:
            img = img.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)

        iw, ih = img.size
        px = (cw - iw) // 2
        py = ch - 12 - ih + dy
        frame_canvas.alpha_composite(img, (px, py))

        photo = rgba_to_colorkey_photo(frame_canvas)
        self.sprite_cache[key] = photo
        return photo

    def _bind_events(self):
        self.canvas.bind("<ButtonPress-1>", self._on_left_press)
        self.canvas.bind("<B1-Motion>", self._on_left_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_left_release)
        self.canvas.bind("<Button-3>", self._on_right_click)
        self.root.protocol("WM_DELETE_WINDOW", self.quit_app)

    def _apply_geometry(self):
        self.root.geometry(f"{self.win_w}x{self.win_h}+{int(self.x)}+{int(self.y)}")
        if self.bubble.visible:
            self.bubble.reposition(int(self.x + self.win_w // 2), int(self.y + self.pad_top))

    # ==================== 全屏隐身 / 显隐 / 鼠标穿透 / 开机自启 ====================

    def _get_own_hwnds(self) -> Set[int]:
        hwnds = set()
        for win in (
            self.root,
            self.bubble.win,
            self.profile.win,
            self.notes.win,
            self.reminders.win,
            self.ai_chat.win,
            self.ai_chat.settings.win,
            self.soundboard.win,
            self.weibo_settings.win,
        ):
            if win is not None:
                try:
                    if win.winfo_exists():
                        h = get_toplevel_hwnd(win)
                        if h:
                            hwnds.add(h)
                except Exception:
                    pass
        return hwnds

    def _fullscreen_check_loop(self):
        own_hwnds = self._get_own_hwnds()
        fg_title = get_foreground_window_title(own_hwnds)
        if fg_title:
            self.last_active_window_title = fg_title

        if self.save_data.get("fullscreen_autohide", True) and not self.user_hidden:
            fs = is_another_app_fullscreen(own_hwnds)
            if fs and not self.hidden_by_fullscreen:
                self.hidden_by_fullscreen = True
                self.bubble.hide()
                self.root.withdraw()
            elif not fs and self.hidden_by_fullscreen:
                self.hidden_by_fullscreen = False
                self.root.deiconify()
                self.root.attributes("-topmost", self.save_data["topmost"])
                if self.click_through:
                    self._apply_click_through(True)
        elif self.hidden_by_fullscreen and not self.user_hidden:
            self.hidden_by_fullscreen = False
            self.root.deiconify()
        self.root.after(FULLSCREEN_CHECK_MS, self._fullscreen_check_loop)

    def toggle_visibility(self):
        self.user_hidden = not self.user_hidden
        if self.user_hidden:
            self.bubble.hide()
            self.root.withdraw()
        else:
            self.hidden_by_fullscreen = False
            self.root.deiconify()
            self.root.attributes("-topmost", self.save_data["topmost"])
            if self.click_through:
                self._apply_click_through(True)
            self.say("我回来啦芋友！刚才有没有想我呀？", duration_ms=3200)

    def _apply_click_through(self, enabled: bool):
        set_window_click_through(self.root, enabled)
        try:
            self.root.attributes("-alpha", 0.84 if enabled else 1.0)
        except Exception:
            pass

    def toggle_click_through(self):
        self.click_through = not self.click_through
        self.save_data["click_through"] = self.click_through
        self._apply_click_through(self.click_through)
        self._save_progress()
        if self.click_through:
            self.say("已开启鼠标穿透模式（点击会直接穿过我，绝不挡操作），可随时从右下角系统托盘关闭~", duration_ms=5200)
        else:
            self.say("已关闭鼠标穿透！现在可以正常戳我、摸头和拖拽啦~", duration_ms=3400)

    def toggle_fullscreen_autohide(self):
        self.save_data["fullscreen_autohide"] = not self.save_data.get("fullscreen_autohide", True)
        self._save_progress()
        if self.save_data["fullscreen_autohide"]:
            self.say("已开启全屏自动隐身！打游戏或全屏看番时我会自动藏好不挡画面~", duration_ms=3800)
        else:
            self.say("已关闭全屏自动隐身，即使全屏我也会在旁边陪着你哦！", duration_ms=3400)

    def toggle_autostart(self):
        target = not get_autostart_enabled()
        ok = set_autostart_enabled(target, self.app_dir)
        if ok:
            if target:
                self.say("已开启开机自动启动！以后一开电脑就能看到小只芋啦~", duration_ms=3800)
            else:
                self.say("已关闭开机自动启动，想我的时候再手动叫我出来吧！", duration_ms=3400)
        else:
            self.say("设置开机自启失败了，请检查系统安全软件是否拦截了注册表写入。", duration_ms=4200)

    # ==================== B站直播间开播监测 ====================

    def _live_poll_loop(self):
        if self.save_data.get("live_monitor", True):
            self.live_monitor.check_async(manual=False)
        self.root.after(LIVE_POLL_INTERVAL_MS, self._live_poll_loop)

    def manual_check_live(self):
        self.say("正在悄悄去 B 站直播间偷看一眼……", duration_ms=2200)
        self.live_monitor.check_async(manual=True)

    def _on_live_status_update(self, is_live: bool, title: str, area: str, just_went_live: bool, is_manual: bool):
        if title == "__ERROR__":
            if is_manual:
                self.say("网络好像有点小卡顿，暂时连不上 B 站直播间接口哦~", duration_ms=3800)
            return

        self._update_live_badge()
        today_s = self._today_str()
        if is_live and self.save_data.get("streamed_today_date") != today_s:
            self.save_data["streamed_today_date"] = today_s
            self._save_progress()

        self.profile.refresh()
        if self.tray:
            self.tray.update_tooltip(
                f"小只芋桌宠 - 🔴 正在直播：《{title}》" if is_live else "小只芋桌宠 (左键显隐 / 右键菜单)"
            )

        if just_went_live:
            if not self.is_actions_disabled():
                self.bounce_ticks = 6
                if self.state == "sleepy":
                    self.state = "idle"
            if not self.is_quiet_muted():
                self.audio.play_event("live", fallback_sfx="live.wav")
            if not self.user_hidden and not self.hidden_by_fullscreen and not self.is_quiet_muted():
                area_part = f"【{area}】" if area else ""
                self.say(
                    f"🔴 小只芋开播啦！{area_part}《{title or '直播中'}》——点击气泡直接进直播间支援！",
                    duration_ms=9000,
                    on_click=self.open_live_room,
                    proactive=True,
                )
                if not self.is_actions_disabled():
                    self.spawn_particles(["🔴", "✦", "★", "♥"], "#FF4D79", count=9)
        elif is_manual:
            if is_live:
                self.say(
                    f"🔴 正在直播中！标题：《{title or '直播中'}》——点我直达直播间！",
                    duration_ms=6500,
                    on_click=self.open_live_room,
                )
            else:
                self.say("刚去 B 站直播间看了一眼，小只芋目前还没开播哦~", duration_ms=3800)

        # 周一至周六 10:10 若仍未开播（周日休息不执行），自动查询小只芋最新微博
        if not is_live:
            self._maybe_trigger_nolive_weibo_check()

    def _on_late_stream_egg(self):
        if self.user_hidden or self.hidden_by_fullscreen or self.is_quiet_muted():
            return
        if self.save_data.get("chatter_mode", "occasional") != "off":
            self.say(random.choice(LATE_STREAM_EGG_QUOTES), duration_ms=5200, proactive=True)

    def _badge_base_y(self) -> int:
        """计算头顶徽章紧贴呆毛上方的基准纵坐标（随缩放自适应，不再飘得过高）"""
        return max(14, self.pad_top + int(round(12 * self.scale)) - 16)

    def _update_live_badge(self):
        for item in (self.live_badge_bg, self.live_badge_dot, self.live_badge_txt):
            if item:
                self.canvas.delete(item)
        self.live_badge_bg = None
        self.live_badge_dot = None
        self.live_badge_txt = None

        if self.live_monitor.is_live:
            cx = self.win_w // 2
            y = self._badge_base_y()
            self.live_badge_bg = draw_round_rect(
                self.canvas,
                cx - 31, y - 10, cx + 31, y + 10, 10,
                fill="#FF4A78", outline="#FFFFFF", width=1.5,
            )
            self.live_badge_dot = self.canvas.create_oval(
                cx - 22, y - 3.5, cx - 15, y + 3.5,
                fill="#FFFFFF", outline="#FFD1DE", width=1,
            )
            self.live_badge_txt = self.canvas.create_text(
                cx + 5, y, text="LIVE",
                font=(THEME["font"], 8, "bold"),
                fill="#FFFFFF",
            )
            for item in (self.live_badge_bg, self.live_badge_dot, self.live_badge_txt):
                self.canvas.tag_bind(item, "<Button-1>", lambda _e: self.open_live_room())

    def open_live_room(self):
        webbrowser.open(BILIBILI_LIVE_URL)

    def open_bilibili_space(self):
        webbrowser.open(BILIBILI_SPACE_URL)

    # ==================== 微博动态每小时监测 & 10:10 未开播自动查询 ====================

    def open_weibo_profile(self):
        webbrowser.open(WEIBO_PROFILE_URL)

    def open_weibo_url(self, url: str):
        target = (url or "").strip()
        webbrowser.open(target if target.startswith("http") else WEIBO_PROFILE_URL)

    def _weibo_startup_sync(self):
        if self.weibo_monitor.config.enabled:
            self.weibo_monitor.check_async(reason="startup_sync")

    def _weibo_poll_loop(self):
        if self.weibo_monitor.config.enabled:
            self.weibo_monitor.check_async(reason="hourly")
        self.root.after(WEIBO_POLL_INTERVAL_MS, self._weibo_poll_loop)

    def manual_check_weibo(self):
        self.say("正在悄悄去微博看小只芋发了什么新消息……", duration_ms=2600)
        self.weibo_monitor.check_async(reason="manual")

    def _maybe_trigger_nolive_weibo_check(self, now: Optional[datetime.datetime] = None) -> bool:
        """
        小只芋每天早上 10 点直播：
        周一至周六 10:10 起若仍未开播（星期天休息不执行），自动查询小只芋最新微博并播报。
        """
        if not self.weibo_monitor.config.enabled:
            return False
        now_dt = now or datetime.datetime.now()
        if not should_run_nolive_weibo_check(
            now=now_dt,
            is_live=self.live_monitor.is_live,
            streamed_today_date=str(self.save_data.get("streamed_today_date", "")),
            weibo_nolive_checked_date=str(self.save_data.get("weibo_nolive_checked_date", "")),
        ):
            return False
        self.save_data["weibo_nolive_checked_date"] = now_dt.date().isoformat()
        self._save_progress()
        self.weibo_monitor.check_async(reason="no_live_1010")
        return True

    def _on_weibo_result(self, post: Optional[WeiboPost], reason: str, error_code: str):
        if post is not None:
            prev_id = str(self.save_data.get("last_weibo_id", "")).strip()
            has_new_post = is_newer_post(post.post_id, prev_id)

            self.save_data["last_weibo_id"] = post.post_id
            self.save_data["last_weibo_text"] = post.text
            self.save_data["last_weibo_time"] = post.created_at
            self.save_data["last_weibo_url"] = post.url
            self._save_progress()
            self.profile.refresh()

            snippet = format_weibo_snippet(post.text, max_len=92)
            time_tag = f"（{post.created_at}）" if post.created_at else ""
            target_url = post.url or WEIBO_PROFILE_URL

            if reason == "no_live_1010":
                if not self.is_actions_disabled():
                    self.bounce_ticks = 6
                    if self.state == "sleepy":
                        self.state = "idle"
                if not self.is_quiet_muted():
                    self.say(
                        f"⏰ 10:10 啦小只芋还没开播，我帮你查了她的最新微博{time_tag}：\n“{snippet}”\n(点我直达微博查看)",
                        duration_ms=11000,
                        on_click=lambda u=target_url: self.open_weibo_url(u),
                        proactive=True,
                    )
                    if not self.is_actions_disabled():
                        self.spawn_particles(["🐦", "✦", "♡"], "#FF7AA2", count=6)
            elif reason == "manual":
                self.bounce_ticks = 5
                self.say(
                    f"🐦 小只芋最新微博{time_tag}：\n“{snippet}”\n(点我直达微博查看)",
                    duration_ms=9500,
                    on_click=lambda u=target_url: self.open_weibo_url(u),
                )
                self.spawn_particles(["🐦", "✦"], "#7EB6F5", count=5)
            elif reason in ("hourly", "startup_sync") and has_new_post:
                if not self.is_actions_disabled():
                    self.bounce_ticks = 6
                    if self.state == "sleepy":
                        self.state = "idle"
                if not self.is_quiet_muted():
                    self.say(
                        f"🐦 小只芋发新微博啦！{time_tag}\n“{snippet}”\n(点我直达微博查看)",
                        duration_ms=11000,
                        on_click=lambda u=target_url: self.open_weibo_url(u),
                        proactive=True,
                    )
                    if not self.is_actions_disabled():
                        self.spawn_particles(["🐦", "✦", "★", "♥"], "#FF7AA2", count=8)
            return

        # 拉取失败时的友好反馈
        self.profile.refresh()
        if reason == "no_live_1010":
            if not self.is_quiet_muted():
                if error_code == "need_auth":
                    self.say(
                        "⏰ 10:10 啦小只芋今天还没开播！点我扫码登录微博就能自动帮你查最新微博，或右键直接打开微博主页~",
                        duration_ms=9500,
                        on_click=self.weibo_settings.show,
                        proactive=True,
                    )
                else:
                    self.say(
                        "⏰ 10:10 啦小只芋今天还没开播！刚去查微博有点网络卡顿，点我直接打开小只芋微博主页看看吧~",
                        duration_ms=8500,
                        on_click=self.open_weibo_profile,
                        proactive=True,
                    )
        elif reason == "manual":
            if error_code == "need_auth":
                self.say(
                    "🐦 还没有登录微博哦！点我弹出二维码，用手机微博扫一扫就能直接登录并自动读取小只芋最新微博~",
                    duration_ms=8500,
                    on_click=self.weibo_settings.show,
                )
            else:
                self.say(
                    "🐦 暂时连不上微博接口，点我直接用浏览器打开小只芋微博主页看看吧~",
                    duration_ms=6500,
                    on_click=self.open_weibo_profile,
                )

    # ==================== 交互事件与分部位触摸 ====================

    def _on_left_press(self, event):
        if self.state in ("ufo_arrive", "ufo_depart") or self.is_quitting:
            return
        # 如果点到了 🔴 LIVE 徽章，直接跳转直播间不进入拖拽
        if self.live_badge_bg:
            bx1, by1, bx2, by2 = self.canvas.bbox(self.live_badge_bg)
            if bx1 <= event.x <= bx2 and by1 <= event.y <= by2:
                return
        self.press_root_x = event.x_root
        self.press_root_y = event.y_root
        self.press_canvas_x = event.x
        self.press_canvas_y = event.y
        self.press_win_x = self.x
        self.press_win_y = self.y
        self.last_drag_x = event.x_root
        self.dragging = False

    def _on_left_drag(self, event):
        if self.state in ("ufo_arrive", "ufo_depart") or self.is_quitting:
            return
        dx = event.x_root - self.press_root_x
        dy = event.y_root - self.press_root_y
        if not self.dragging and (abs(dx) > 6 or abs(dy) > 6):
            self.dragging = True
            if self.click_timer:
                self.root.after_cancel(self.click_timer)
                self.click_timer = None
            self.state = "grabbed"
            self.vy = 0.0
            self.say(random.choice(GRAB_QUOTES), duration_ms=3200)

        if self.dragging:
            step_dx = event.x_root - self.last_drag_x
            self.last_drag_x = event.x_root
            target_angle = max(-12.0, min(12.0, -step_dx * 1.1))
            self.swing_angle = self.swing_angle * 0.65 + target_angle * 0.35

            self.x = self.press_win_x + dx
            self.y = self.press_win_y + dy
            self._apply_geometry()

    def _on_left_release(self, _event):
        if self.state in ("ufo_arrive", "ufo_depart") or self.is_quitting:
            return
        if self.dragging:
            self.dragging = False
            self.swing_angle = 0.0
            wl, wt, wr, wb = get_work_area()
            ground_y = wb - self.win_h
            if self.save_data["gravity"] and self.y < ground_y - 6:
                self.state = "fall"
                self.vy = 0.0
            else:
                self.x = max(wl, min(wr - self.win_w, self.x))
                self.y = max(wt, min(ground_y, self.y))
                self._apply_geometry()
                self.state = "idle"
                self.state_until = time.time() + random.uniform(12.0, 18.0)
                self.say(random.choice(LAND_QUOTES), duration_ms=2600)
                self._save_progress()
            return

        if self.click_timer is not None:
            self.root.after_cancel(self.click_timer)
            self.click_timer = None
            self.open_bubble_chat_input()
        else:
            self.click_timer = self.root.after(230, self._handle_single_click)

    def _handle_single_click(self):
        """单击小只芋：直接触发摸摸头互动"""
        self.click_timer = None
        if self.bubble.input_mode:
            self.bubble.hide()
        self.do_headpat()

    def open_bubble_chat_input(self):
        """双击小只芋或点击 AI 回复气泡：在同款对话气泡中弹出空白输入框直接聊天"""
        if self.user_hidden or self.hidden_by_fullscreen or self.is_full_muted():
            return
        if not self.ai_chat.client.is_configured():
            self.say(
                "还没有接入大模型 API 哦！点我打开 API 设置填好 Key，之后双击我就能在气泡里直接聊天啦~",
                duration_ms=7000,
                on_click=self.ai_chat.settings.show,
            )
            return

        # 弹出输入气泡时停在原地面向用户
        if self.state == "walk":
            self._trigger_turn(False)
        if self.state in ("walk", "sleepy"):
            self.state = "idle"
        self.state_until = time.time() + 18.0

        self.bubble.show_input(
            anchor_cx=int(self.x + self.win_w // 2),
            anchor_top_y=int(self.y + self.pad_top),
            on_submit=self._on_bubble_chat_submit,
            topmost=self.save_data["topmost"],
        )

    def _on_bubble_chat_submit(self, user_text: str):
        """用户在空白气泡中按 Enter 发送后的 AI 对话处理"""
        self.say("唔……让小只芋想一想…", duration_ms=15_000)

        def _on_reply(clean_reply: str, done_list: List[str]):
            body = clean_reply
            if done_list:
                body = f"{clean_reply}\n✨ {'；'.join(done_list)}"
            self.say(
                body,
                duration_ms=14_000,
                on_click=self.open_bubble_chat_input,
            )

        def _on_error(err_msg: str):
            self.say(
                f"信号好像断了一下：{err_msg}\n（点击气泡可重试）",
                duration_ms=7000,
                on_click=self.open_bubble_chat_input,
            )

        self.ai_chat.send_from_bubble(user_text, on_reply=_on_reply, on_error=_on_error)

    def do_headpat(self):
        self._ensure_daily_reset()
        self.bounce_ticks = 6
        if self.state == "sleepy":
            self.state = "idle"
            self.state_until = time.time() + 12.0
        else:
            self.state_until = max(self.state_until, time.time() + 10.0)
        self.save_data["headpat_count"] += 1
        if self.save_data["daily_headpat"] < DAILY_HEADPAT_LIMIT:
            self.save_data["daily_headpat"] += 1
            self._add_affection(HEADPAT_AFFECTION)
            rem = DAILY_HEADPAT_LIMIT - self.save_data["daily_headpat"]
            self.say(f"{random.choice(HEADPAT_QUOTES)} (好感+{HEADPAT_AFFECTION}，今日剩余{rem}次)")
        else:
            self.say("头毛都被你揉乱啦~今天摸头加分已经上限了，不过继续摸也可以哦！")
        self.spawn_particles(["♥", "♡", "💕", "✦"], "#FF6B9D", count=7)
        if not self.audio.play_soundboard("曼波", force=False):
            self.audio.play_event("headpat")
        self._save_progress()
        self.profile.refresh()

    def play_soundboard_button(self, folder_name: str) -> Optional[str]:
        """点击声音按钮：随机播放对应文件夹里的音频，并配合小只芋欢快弹跳与音符粒子"""
        stem = self.audio.play_soundboard(folder_name, force=True)
        if stem:
            self.bounce_ticks = 6
            if self.state == "sleepy":
                self.state = "idle"
            self.spawn_particles(["🎵", "♪", "✦", "♡"], "#FF7AA2", count=5)
        return stem

    def open_soundboard_folder(self):
        d = self.audio.soundboard_dir
        d.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(str(d))
        except Exception:
            pass

    # ==================== 投喂、造型与动作 ====================

    def on_ai_chat_reply(self, reply: str, show_speech_bubble: bool = True):
        """AI 回复到达后：桌宠同步弹跳、情绪粒子、桌面气泡与每日温和好感奖励"""
        self._ensure_daily_reset()
        self.bounce_ticks = 6
        if self.state == "sleepy":
            self.state = "idle"
            self.state_until = time.time() + 14.0
        else:
            self.state_until = max(self.state_until, time.time() + 12.0)

        # 根据回复内容自动匹配萌系情绪粒子
        if any(k in reply for k in ("奶茶", "蛋糕", "甜", "好喝", "波波")):
            self.spawn_particles(["🧋", "♥", "✦"], "#F2729B", count=6)
        elif any(k in reply for k in ("困", "睡觉", "晚安", "呼噜")):
            self.spawn_particles(["Z", "z", "♡"], "#8DA6D9", count=4)
        elif any(k in reply for k in ("呆毛", "生气", "哼", "坏人", "骗子")):
            self.spawn_particles(["!", "⚡", "✦"], "#E65C8A", count=5)
        elif any(k in reply for k in ("无畏契约", "三角洲", "枪", "排位", "爆头")):
            self.spawn_particles(["✦", "★", "⚡"], "#D94A7B", count=5)
        else:
            self.spawn_particles(["♥", "♡", "✦"], "#FF6B9D", count=5)

        if show_speech_bubble:
            short = reply.replace("\n", " ").strip()
            if len(short) > 100:
                short = short[:99] + "…"
            self.say(
                short,
                duration_ms=11_000,
                on_click=self.open_bubble_chat_input if self.ai_chat.client.is_configured() else None,
            )
        self.audio.play_event("poke")

        if self.save_data.get("daily_ai_chat", 0) < DAILY_AI_CHAT_LIMIT:
            self.save_data["daily_ai_chat"] = self.save_data.get("daily_ai_chat", 0) + 1
            self._add_affection(AI_CHAT_AFFECTION)
            self._save_progress()
            self.profile.refresh()

    def _add_affection(self, delta: int, proactive: bool = False):
        old_title = get_title_info(self.save_data["affection"])[0][1]
        self.save_data["affection"] += delta
        new_title = get_title_info(self.save_data["affection"])[0][1]
        if new_title != old_title:
            self.root.after(
                1800,
                lambda: self.say(
                    f"🎉 恭喜解锁新芋友称号：【{new_title}】！谢谢芋友一直陪着我~",
                    duration_ms=5500,
                    proactive=proactive,
                ),
            )

    def feed_milktea(self):
        self._ensure_daily_reset()
        if self.save_data["daily_milktea"] >= DAILY_MILKTEA_LIMIT:
            self.bounce_ticks = 4
            self.say(
                f"嗝——今天已经喝满 {DAILY_MILKTEA_LIMIT} 杯奶茶啦！再喝小肚子要圆滚滚了，明天再投喂吧~",
                duration_ms=4800,
            )
            return

        self.state = "milktea"
        self.state_until = time.time() + 12.0
        self.bounce_ticks = 6
        self.save_data["daily_milktea"] += 1
        self.save_data["milktea_count"] += 1
        self._add_affection(MILKTEA_AFFECTION)
        rem = DAILY_MILKTEA_LIMIT - self.save_data["daily_milktea"]
        self.say(f"{random.choice(MILKTEA_QUOTES)} (好感+{MILKTEA_AFFECTION}，今日剩{rem}杯)", duration_ms=5000)
        self.spawn_particles(["🧋", "♥", "✦", "♡"], "#F2729B", count=8)
        self.audio.play_event("milktea")
        self._save_progress()
        self.profile.refresh()

    def start_reading(self):
        self.state = "reading"
        self.state_until = time.time() + 12.0
        self.say(random.choice(READING_QUOTES), duration_ms=5000)
        self.spawn_particles(["🍅", "📖", "✦"], "#E85D75", count=5)

    def start_gaming(self):
        self.state = "gaming"
        self.live2d_tick = 0
        self.state_until = time.time() + 12.0
        self.bounce_ticks = 4
        self.say(random.choice(GAMING_QUOTES), duration_ms=5200)
        self.spawn_particles(["🎮", "★", "✦", "⚡"], "#FF7AA2", count=6)

    def start_exclusive_action(self):
        form = self.save_data.get("form", "angel")
        if form == "hooded":
            form = "subculture"
        meta = EXCLUSIVE_ACTION_INFO.get(form, EXCLUSIVE_ACTION_INFO["angel"])
        self.state = "exclusive"
        self.live2d_tick = 0
        self.state_until = time.time() + 4.0
        self.bounce_ticks = 0 if f"exclusive_{form}" in self.live2d_sequences else 4
        self.say(random.choice(meta["quotes"]), duration_ms=5200)
        self.spawn_particles(meta["particles"], meta["color"], count=8)

    def start_sleep(self):
        self.state = "sleepy"
        self.state_until = time.time() + 12.0
        self.say(random.choice(SLEEP_QUOTES), duration_ms=4800)

    def on_game_result(self, game: str, outcome: str, detail: str = ""):
        """扫雷 / 五子棋胜负结束时，联动桌宠切换对应胜利开心或委屈不服气表情"""
        self._ensure_daily_reset()
        if self.state == "walk":
            self._trigger_turn(False)

        aff_note = ""
        user_won = (game == "minesweeper" and outcome == "win") or (game == "gomoku" and outcome == "user_win")
        if user_won and int(self.save_data.get("daily_game_win", 0)) < DAILY_GAME_WIN_LIMIT:
            self.save_data["daily_game_win"] = int(self.save_data.get("daily_game_win", 0)) + 1
            self._add_affection(GAME_WIN_AFFECTION)
            rem = DAILY_GAME_WIN_LIMIT - self.save_data["daily_game_win"]
            aff_note = f" (好感+{GAME_WIN_AFFECTION}，今日游戏加分剩{rem}次)"
            self._save_progress()
            self.profile.refresh()

        if game == "minesweeper":
            if outcome == "win":
                self.state = "win"
                self.state_until = time.time() + 12.0
                self.bounce_ticks = 6
                suffix = f"（{detail}）" if detail else ""
                self.say(f"{random.choice(MINESWEEPER_WIN_QUOTES)}{suffix}{aff_note}", duration_ms=6500)
                self.spawn_particles(["🎉", "★", "♥", "✦"], "#FF6B9D", count=10)
                self.audio.play_event("poke")
            else:
                self.state = "lose"
                self.state_until = time.time() + 12.0
                self.bounce_ticks = 4
                self.say(random.choice(MINESWEEPER_LOSE_QUOTES), duration_ms=5800)
                self.spawn_particles(["💥", "💦", "💫"], "#8DA6D9", count=8)
        elif game == "gomoku":
            if outcome == "user_win":
                # 芋友赢棋 → 小只芋输棋，切换委屈不服气表情
                self.state = "lose"
                self.state_until = time.time() + 12.0
                self.bounce_ticks = 4
                self.say(f"{random.choice(GOMOKU_USER_WIN_QUOTES)}{aff_note}", duration_ms=6500)
                self.spawn_particles(["💦", "😣", "💫"], "#8DA6D9", count=8)
            elif outcome == "pet_win":
                # 小只芋赢棋 → 切换得意星星眼欢呼表情
                self.state = "win"
                self.state_until = time.time() + 12.0
                self.bounce_ticks = 6
                self.say(random.choice(GOMOKU_PET_WIN_QUOTES), duration_ms=6500)
                self.spawn_particles(["✨", "★", "🎉", "♥"], "#FF6B9D", count=10)
                self.audio.play_event("poke")
            else:
                self.state = "idle"
                self.state_until = time.time() + 12.0
                self.bounce_ticks = 5
                self.say(random.choice(GOMOKU_DRAW_QUOTES), duration_ms=5200)
                self.spawn_particles(["🤝", "✦", "♡"], "#F2729B", count=6)

    def set_form(self, form_key: str):
        if form_key == "hooded":
            form_key = "subculture"
        if form_key not in ("angel", "subculture", "gunner"):
            form_key = "angel"
        self.save_data["form"] = form_key
        self.state = "idle"
        self.live2d_tick = 0
        self.state_until = time.time() + 15.0
        self.bounce_ticks = 6
        if form_key == "gunner":
            self.say("「冷酷枪女」直双马尾形态切换完成！专属动作「战术瞄准架枪」已就绪，芋友这局带飞！", duration_ms=5000)
            self.spawn_particles(["✦", "⚡", "★"], "#D94A7B", count=6)
            self.audio.play_event("gunner")
        elif form_key == "subculture":
            self.say("换上「亚文化猫耳帽 + 粉黑棒球棍」新造型啦！专属动作「全垒打挥棒」随时待命~", duration_ms=5000)
            self.spawn_particles(["⚾", "⚡", "★"], "#B35AE2", count=6)
            self.audio.play_event("poke")
        else:
            self.say("切回「天使猫猫」日常露耳形态啦~头侧小翅膀舒展开咯，专属动作「天使展翅撒糖」！", duration_ms=5000)
            self.spawn_particles(["♥", "♪", "✦"], "#F582A7", count=6)
            self.audio.play_event("poke")
        self._save_progress()
        self.profile.refresh()

    def toggle_form(self):
        order = ["angel", "subculture", "gunner"]
        cur = self.save_data.get("form", "angel")
        if cur == "hooded":
            cur = "subculture"
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else "subculture"
        self.set_form(nxt)

    def toggle_walk(self):
        if self.is_actions_disabled() and not self.walk_enabled:
            self.say("当前已开启静默「禁动作」，如需单次散步可点「向左/向右散步」，或先取消勾选「禁动作」哦~", duration_ms=3600)
            return
        self.walk_enabled = not self.walk_enabled
        if self.walk_enabled:
            if self.is_actions_disabled():
                self.say("当前已开启静默「禁动作」，已记录开启桌面散步，取消「禁动作」后就会恢复自由巡逻~", duration_ms=3400)
                return
            self.state = "walk"
            self.live2d_tick = 0
            self.state_until = time.time() + 12.0
            self.vx = random.choice([-1.35, 1.35]) * self.scale
            self._trigger_turn(self.vx < 0)
            self.say("出发巡逻桌面啦！哒哒哒~", duration_ms=3000)
        else:
            if self.state == "walk":
                self.state = "idle"
                self.live2d_tick = 0
                self._trigger_turn(False)
            self.say("好嘞，那我就在这里乖乖待着陪你~", duration_ms=3000)

    def start_walk(self, direction: str = "right"):
        go_left = (direction == "left")
        self.state = "walk"
        self.live2d_tick = 0
        self.state_until = time.time() + 12.0
        self.vx = (-1.35 if go_left else 1.35) * self.scale
        self._trigger_turn(go_left)
        self.say("向左散步去咯！哒哒哒~" if go_left else "向右散步去咯！哒哒哒~", duration_ms=2600)

    def set_scale(self, new_scale: float):
        wl, wt, wr, wb = get_work_area()
        old_cx = self.x + self.win_w / 2
        old_bottom = self.y + self.win_h
        self.scale = new_scale
        self._rebuild_scale_metrics()
        self.x = max(wl, min(wr - self.win_w, old_cx - self.win_w / 2))
        self.y = max(wt, min(wb - self.win_h, old_bottom - self.win_h))
        self._apply_geometry()
        self._update_pomo_badge()
        self._update_live_badge()
        self._save_progress()
        label = "大只芋" if new_scale > 1.1 else ("小只芋" if new_scale < 0.9 else "标准尺寸")
        self.say(f"变身【{label}】形态成功！", duration_ms=2800)

    def toggle_gravity(self):
        self.save_data["gravity"] = not self.save_data["gravity"]
        if self.save_data["gravity"]:
            wl, wt, wr, wb = get_work_area()
            if self.y < wb - self.win_h - 6:
                self.state = "fall"
                self.vy = 0.0
            self.say("已开启重力吸附，松手后会乖乖落回任务栏上~", duration_ms=3200)
        else:
            self.say("已开启天使悬浮模式！现在可以把我摆在屏幕任何地方哦~", duration_ms=3200)
        self._save_progress()

    def toggle_topmost(self):
        self.save_data["topmost"] = not self.save_data["topmost"]
        self.root.attributes("-topmost", self.save_data["topmost"])
        self.bubble.win.attributes("-topmost", self.save_data["topmost"])
        self._save_progress()

    def is_proactive_muted(self) -> bool:
        return bool(self.save_data.get("quiet_mute_speech", False))

    def is_full_muted(self) -> bool:
        return bool(self.save_data.get("quiet_full_mute", False))

    def is_quiet_muted(self) -> bool:
        return self.is_proactive_muted() or self.is_full_muted()

    def is_actions_disabled(self) -> bool:
        return bool(self.save_data.get("quiet_disable_actions", False))

    def set_quiet_mute_speech(self, enabled: bool):
        enabled = bool(enabled)
        self.save_data["quiet_mute_speech"] = enabled
        self._save_progress()
        self.profile.refresh()
        if enabled:
            self.say("🔇 已开启静默「禁言」，接下来我不会再主动说话啦~", duration_ms=2800)
        else:
            self.say("🔊 已关闭静默「禁言」，又可以主动陪你唠嗑啦~", duration_ms=2800)

    def toggle_quiet_mute_speech(self):
        self.set_quiet_mute_speech(not self.is_proactive_muted())

    def set_quiet_full_mute(self, enabled: bool):
        enabled = bool(enabled)
        self.save_data["quiet_full_mute"] = enabled
        if enabled:
            self.bubble.hide()
        self._save_progress()
        self.profile.refresh()
        if not enabled:
            self.say("🔊 已关闭「完全禁言」，点击和互动气泡已恢复~", duration_ms=2800)

    def toggle_quiet_full_mute(self):
        self.set_quiet_full_mute(not self.is_full_muted())

    def set_quiet_disable_actions(self, enabled: bool):
        enabled = bool(enabled)
        self.save_data["quiet_disable_actions"] = enabled
        if enabled and self.state in ("walk", "gaming", "exclusive", "reading", "sleepy"):
            self.state = "idle"
            self.live2d_tick = 0
            self.turn_ticks = 0
            self.facing_left = False
            self.vx = 0.0
            self.state_until = time.time() + 18.0
        self._save_progress()
        self.profile.refresh()
        if enabled:
            self.say("🧍 已开启静默「禁动作」，我会乖乖待在原地不动，除非你选择互动动作~", duration_ms=3400)
        else:
            self.say("🐾 已关闭静默「禁动作」，我又可以自由走动和做动作啦~", duration_ms=3000)

    def toggle_quiet_disable_actions(self):
        self.set_quiet_disable_actions(not self.is_actions_disabled())

    def set_chatter_mode(self, mode: str):
        if mode not in ("active", "occasional", "off"):
            mode = "occasional"
        self.save_data["chatter_mode"] = mode
        if mode != "off" and self.is_quiet_muted():
            self.save_data["quiet_mute_speech"] = False
            self.save_data["quiet_full_mute"] = False
        self._save_progress()
        self.profile.refresh()
        labels = {
            "active": "已切换为「活泼」模式！我会经常跟你唠嗑的~",
            "occasional": "已切换为「偶尔」模式，隔一会儿才冒个泡陪你~",
            "off": "已切换为「仅互动时说话」模式，安安静静陪你工作学习！",
        }
        self.say(labels[mode], duration_ms=3400)

    def set_audio_enabled(self, enabled: bool):
        self.save_data["audio_enabled"] = bool(enabled)
        self.audio.set_enabled(enabled)
        self._save_progress()
        self.say("声音已开启！" if enabled else "已静音，只用文字气泡和你交流~", duration_ms=2800)

    def set_audio_volume(self, vol: int):
        self.save_data["audio_volume"] = vol
        self.save_data["audio_enabled"] = True
        self.audio.set_enabled(True)
        self.audio.set_volume(vol)
        self._save_progress()
        self.audio.play_event("reminder", fallback_sfx="pop.wav")
        self.say(f"音量已调整为 {vol}% ~", duration_ms=2400)

    def open_data_folder(self):
        try:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            os.startfile(str(self.data_dir))
        except Exception:
            pass

    # ==================== 统一提醒与专注中心（番茄钟 + 倒计时 + 喝水提醒） ====================

    def _cancel_active_timer(self):
        self.pomodoro_remaining = 0
        if self.pomodoro_timer_id:
            try:
                self.root.after_cancel(self.pomodoro_timer_id)
            except Exception:
                pass
            self.pomodoro_timer_id = None
        self._update_pomo_badge()
        self._update_live_badge()

    def toggle_pomodoro(self):
        if self.pomodoro_remaining > 0 and self.active_timer_kind == "pomodoro":
            self._cancel_active_timer()
            self.say("番茄钟已取消~累了的话休息一下也没关系哦！", duration_ms=3200)
            self.profile.refresh()
            self.reminders.refresh()
            return

        self._cancel_active_timer()
        self.active_timer_kind = "pomodoro"
        self.active_timer_label = "专注"
        self.pomodoro_remaining = 25 * 60
        self.say(random.choice(POMODORO_START_QUOTES), duration_ms=5000)
        self.spawn_particles(["🍅", "✦"], "#F26D94", count=5)
        self._update_pomo_badge()
        self._update_live_badge()
        self._tick_pomodoro()
        self.profile.refresh()
        self.reminders.refresh()

    def start_custom_timer(self, minutes: int, label: str = "倒计时"):
        self._cancel_active_timer()
        self.active_timer_kind = "custom"
        self.active_timer_label = label
        self.pomodoro_remaining = minutes * 60
        self.say(f"⏳ 好嘞！已设定 {minutes} 分钟倒计时「{label}」，到点我会叫你哦~", duration_ms=4200)
        self.spawn_particles(["⏰", "✦"], "#F26D94", count=4)
        self._update_pomo_badge()
        self._update_live_badge()
        self._tick_pomodoro()
        self.profile.refresh()
        self.reminders.refresh()

    def _tick_pomodoro(self):
        if self.pomodoro_remaining <= 0:
            return
        self.pomodoro_remaining -= 1
        self._update_pomo_badge()
        self.profile.refresh()
        self.reminders.refresh()
        if self.pomodoro_remaining == 0:
            self.pomodoro_timer_id = None
            if not self.is_actions_disabled():
                self.bounce_ticks = 6
            self.audio.play_event("reminder", fallback_sfx="reminder.wav")
            if self.active_timer_kind == "pomodoro":
                self.save_data["pomodoro_count"] += 1
                self._add_affection(POMODORO_AFFECTION)
                if not self.is_actions_disabled():
                    self.state = "milktea"
                    self.state_until = time.time() + 10.0
                self.say(random.choice(POMODORO_DONE_QUOTES), duration_ms=6500)
                if not self.is_actions_disabled():
                    self.spawn_particles(["🎉", "♥", "🧋", "★"], "#FF6B9D", count=10)
                self._save_progress()
            else:
                self.say(f"⏰ 「{self.active_timer_label}」时间到啦！{random.choice(CUSTOM_TIMER_DONE_QUOTES)}", duration_ms=6500)
                if not self.is_actions_disabled():
                    self.spawn_particles(["⏰", "✦", "★"], "#FF6B9D", count=8)
            self._update_live_badge()
            self.profile.refresh()
            self.reminders.refresh()
        else:
            self.pomodoro_timer_id = self.root.after(1000, self._tick_pomodoro)

    def _update_pomo_badge(self):
        for item in (self.pomo_badge_bg, self.pomo_badge_txt):
            if item:
                self.canvas.delete(item)
        self.pomo_badge_bg = None
        self.pomo_badge_txt = None
        if self.pomodoro_remaining > 0:
            mm, ss = divmod(self.pomodoro_remaining, 60)
            cx = self.win_w // 2
            y = self._badge_base_y() - (23 if self.live_monitor.is_live else 0)
            y = max(11, y)
            icon = "🍅" if self.active_timer_kind == "pomodoro" else "⏳"
            self.pomo_badge_bg = draw_round_rect(
                self.canvas,
                cx - 37, y - 10, cx + 37, y + 10, 10,
                fill="#FFF7FA", outline="#E986A8", width=1.5,
            )
            self.pomo_badge_txt = self.canvas.create_text(
                cx, y, text=f"{icon} {mm:02d}:{ss:02d}",
                font=(THEME["font"], 8, "bold"),
                fill=THEME["ink"],
            )

    def set_hydration_interval(self, minutes: int):
        self.save_data["hydration_minutes"] = max(0, int(minutes))
        self._save_progress()
        self._schedule_hydration()
        self.profile.refresh()
        self.reminders.refresh()
        if minutes > 0:
            self.say(f"💧 喝水与久坐提醒已开启：每隔 {minutes} 分钟我会提醒你起来喝水活动哦！", duration_ms=3800)
        else:
            self.say("💧 已关闭定时喝水提醒，记得自己也要多喝水呀！", duration_ms=3200)

    def _schedule_hydration(self):
        if self.hydration_timer_id:
            try:
                self.root.after_cancel(self.hydration_timer_id)
            except Exception:
                pass
            self.hydration_timer_id = None
        mins = int(self.save_data.get("hydration_minutes", 45))
        if mins > 0:
            self.hydration_timer_id = self.root.after(mins * 60_000, self._on_hydration_trigger)

    def _on_hydration_trigger(self):
        self.hydration_timer_id = None
        if not self.user_hidden and not self.hidden_by_fullscreen and not self.is_quiet_muted():
            if not self.is_actions_disabled():
                self.bounce_ticks = 6
                self.spawn_particles(["💧", "✦", "♡"], "#7EB6F5", count=6)
            self.say(random.choice(HYDRATION_REMINDER_QUOTES), duration_ms=6500, proactive=True)
            self.audio.play_event("reminder", fallback_sfx="reminder.wav")
        self._schedule_hydration()

    def add_scheduled_reminder(self, time_str: str, label: str, now: Optional[datetime.datetime] = None) -> str:
        """
        添加一条指定时间提醒（支持 'HH:MM' 或 'YYYY-MM-DD HH:MM'），持久化保存至 pet_save.json。
        返回格式化后的触发时间字符串；格式无效返回空字符串。
        """
        raw = (time_str or "").strip()
        text = (label or "").strip()
        if not raw or not text:
            return ""
        now_dt = now or datetime.datetime.now()
        target_dt: Optional[datetime.datetime] = None

        m_full = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})\s+(\d{1,2}):(\d{2})$", raw)
        m_hm = re.match(r"^(\d{1,2}):(\d{2})$", raw)
        try:
            if m_full:
                y, mo, d, hh, mm = map(int, m_full.groups())
                target_dt = datetime.datetime(y, mo, d, hh, mm)
            elif m_hm:
                hh, mm = map(int, m_hm.groups())
                target_dt = now_dt.replace(hour=hh, minute=mm, second=0, microsecond=0)
                if target_dt <= now_dt:
                    target_dt += datetime.timedelta(days=1)
        except ValueError:
            return ""

        if target_dt is None:
            return ""

        formatted = target_dt.strftime("%Y-%m-%d %H:%M")
        reminders = self.save_data.setdefault("scheduled_reminders", [])
        reminders.append(
            {
                "id": uuid.uuid4().hex[:8],
                "time": formatted,
                "label": text,
                "done": False,
            }
        )
        reminders.sort(key=lambda r: r.get("time", ""))
        self._save_progress()
        self.reminders.refresh()
        return target_dt.strftime("%H:%M") if target_dt.date() == now_dt.date() else formatted

    def remove_scheduled_reminder(self, reminder_id: str):
        reminders = self.save_data.get("scheduled_reminders", [])
        self.save_data["scheduled_reminders"] = [r for r in reminders if r.get("id") != reminder_id]
        self._save_progress()
        self.reminders.refresh()

    def _check_due_scheduled_reminders(self, now: Optional[datetime.datetime] = None) -> List[dict]:
        """检查并触发所有到点的定时提醒"""
        now_dt = now or datetime.datetime.now()
        now_str = now_dt.strftime("%Y-%m-%d %H:%M")
        reminders = self.save_data.get("scheduled_reminders", [])
        fired: List[dict] = []
        changed = False
        for item in reminders:
            if item.get("done"):
                continue
            t_s = str(item.get("time", "")).strip()
            if t_s and t_s <= now_str:
                item["done"] = True
                fired.append(item)
                changed = True

        if changed:
            # 只保留未触发项与最近几条记录，防止存档无限增长
            pending = [r for r in reminders if not r.get("done")]
            self.save_data["scheduled_reminders"] = pending
            self._save_progress()
            self.reminders.refresh()

        if fired and not self.user_hidden and not self.hidden_by_fullscreen:
            self.bounce_ticks = 6
            if self.state == "sleepy":
                self.state = "idle"
            lines = "；".join(f"「{r.get('label', '提醒')}」" for r in fired)
            self.say(
                f"⏰ 叮咚！到点提醒啦：{lines} ——小只芋准时来叫你咯！",
                duration_ms=9500,
                on_click=self.reminders.show,
            )
            self.spawn_particles(["⏰", "✦", "★", "♥"], "#FF6B9D", count=8)
            self.audio.play_event("reminder", fallback_sfx="reminder.wav")
        return fired

    def _scheduled_reminder_tick(self):
        self._check_due_scheduled_reminders()
        self.root.after(15_000, self._scheduled_reminder_tick)

    # ==================== 精简分层右键菜单 (D1) ====================

    def _make_submenu(self, parent: tk.Menu) -> tk.Menu:
        return tk.Menu(
            parent,
            tearoff=0,
            bg="#FFFCFD",
            fg=THEME["ink"],
            disabledforeground="#A86E86",
            activebackground="#FFE2EE",
            activeforeground=THEME["ink"],
            activeborderwidth=0,
            bd=1,
            relief="flat",
            font=(THEME["font"], 9),
        )

    def _on_right_click(self, event):
        self._ensure_daily_reset()
        self._menu_vars = []
        menu = self._make_submenu(self.root)

        aff = self.save_data["affection"]
        title = get_title_info(aff)[0][1]
        rem_tea = max(0, DAILY_MILKTEA_LIMIT - self.save_data["daily_milktea"])

        menu.add_command(label=f"🐱 小只芋 · {title} (好感 {aff})", state="disabled")
        menu.add_separator()

        # 高频投喂
        tea_label = (
            f"🧋 投喂珍珠奶茶 (+{MILKTEA_AFFECTION}好感 · 剩 {rem_tea}/{DAILY_MILKTEA_LIMIT})"
            if rem_tea > 0
            else f"🧋 投喂珍珠奶茶 (今日已满)"
        )
        menu.add_command(label=tea_label, command=self.feed_milktea)
        menu.add_separator()

        # 三形态切换子菜单
        cur_form = self.save_data.get("form", "angel")
        if cur_form == "hooded":
            cur_form = "subculture"
        ex_meta = EXCLUSIVE_ACTION_INFO.get(cur_form, EXCLUSIVE_ACTION_INFO["angel"])

        form_menu = self._make_submenu(menu)
        form_var = tk.StringVar(value=cur_form)
        self._menu_vars.append(form_var)
        form_menu.add_radiobutton(label="😇 天使猫猫 (日常 · 展翅撒糖)", variable=form_var, value="angel", command=lambda: self.set_form("angel"))
        form_menu.add_radiobutton(label="🧢 亚文化猫耳帽 (球棒 · 全垒打)", variable=form_var, value="subculture", command=lambda: self.set_form("subculture"))
        form_menu.add_radiobutton(label="🔫 冷酷枪女 (直双马尾 · 战术瞄准)", variable=form_var, value="gunner", command=lambda: self.set_form("gunner"))
        menu.add_cascade(label="👗 切换小只芋造型", menu=form_menu)

        # 互动动作子菜单（统一收纳专属动作 / 打游戏 / 看小说 / 摸头 / 散步 / 打瞌睡）
        act_menu = self._make_submenu(menu)
        act_menu.add_command(label=ex_meta["menu_label"], command=self.start_exclusive_action)
        act_menu.add_command(label="🎮 拿手柄打游戏", command=self.start_gaming)
        act_menu.add_command(label="📱 递上番茄小说 (人形扫描仪)", command=self.start_reading)
        act_menu.add_command(label="💕 摸摸头", command=self.do_headpat)
        act_menu.add_command(label="⬅️ 向左散步", command=lambda: self.start_walk("left"))
        act_menu.add_command(label="➡️ 向右散步", command=lambda: self.start_walk("right"))
        act_menu.add_command(label="⏸ 暂停桌面散步" if self.walk_enabled else "🚶 开始桌面散步", command=self.toggle_walk)
        act_menu.add_command(label="😴 哄她打瞌睡 (迟到大王)", command=self.start_sleep)
        act_menu.add_separator()
        act_menu.add_command(label="🛸 重播外星飞碟空降", command=lambda: self.start_ufo_arrive(is_startup=False))
        menu.add_cascade(label="🎬 互动动作", menu=act_menu)

        # 静默模式子菜单（勾选：禁言 + 完全禁言 + 禁动作）
        quiet_menu = self._make_submenu(menu)
        quiet_mute_var = tk.BooleanVar(value=self.is_proactive_muted())
        quiet_full_mute_var = tk.BooleanVar(value=self.is_full_muted())
        quiet_no_act_var = tk.BooleanVar(value=self.is_actions_disabled())
        self._menu_vars.extend([quiet_mute_var, quiet_full_mute_var, quiet_no_act_var])
        quiet_menu.add_checkbutton(
            label="🔇 禁言 (不主动说话)",
            variable=quiet_mute_var,
            command=lambda: self.set_quiet_mute_speech(bool(quiet_mute_var.get())),
        )
        quiet_menu.add_checkbutton(
            label="🔕 完全禁言 (点击/互动也不弹气泡)",
            variable=quiet_full_mute_var,
            command=lambda: self.set_quiet_full_mute(bool(quiet_full_mute_var.get())),
        )
        quiet_menu.add_checkbutton(
            label="🧍 禁动作 (不自主移动/做动作)",
            variable=quiet_no_act_var,
            command=lambda: self.set_quiet_disable_actions(bool(quiet_no_act_var.get())),
        )
        quiet_active = self.is_quiet_muted() or self.is_actions_disabled()
        quiet_label = "🤫 静默模式 (已开启)" if quiet_active else "🤫 静默模式"
        menu.add_cascade(label=quiet_label, menu=quiet_menu)

        # 休闲小游戏子菜单（扫雷 初/中/高 + 五子棋）
        game_menu = self._make_submenu(menu)
        game_menu.add_command(label="💣 扫雷 · 初级 (9×9 · 10雷)", command=lambda: self.minesweeper.show("easy"))
        game_menu.add_command(label="💣 扫雷 · 中级 (16×16 · 40雷)", command=lambda: self.minesweeper.show("medium"))
        game_menu.add_command(label="💣 扫雷 · 高级 (30×16 · 99雷)", command=lambda: self.minesweeper.show("hard"))
        game_menu.add_separator()
        game_menu.add_command(label="⚫⚪ 五子棋 (和小只芋 15×15 对弈)", command=self.gomoku.show)
        menu.add_cascade(label="🎲 休闲小游戏", menu=game_menu)

        # 声音按钮子菜单（动态扫描 soundboard/，新建文件夹即自动多一个同名按钮）
        sb_menu = self._make_submenu(menu)
        sb_buttons = self.audio.list_soundboard_buttons()
        if sb_buttons:
            for folder_name, cnt in sb_buttons:
                lbl = f"🔊 {folder_name} ({cnt})" if cnt > 0 else f"📁 {folder_name} (空)"
                sb_menu.add_command(label=lbl, command=lambda fn=folder_name: self.play_soundboard_button(fn))
            sb_menu.add_separator()
        sb_menu.add_command(label="🎛 打开「声音按钮板」窗口", command=self.soundboard.show)
        sb_menu.add_command(label="⏹ 停止当前播放", command=self.audio.stop)
        sb_menu.add_command(label="📂 打开声音文件夹 (新建即加按钮)", command=self.open_soundboard_folder)
        menu.add_cascade(label="🎵 声音按钮", menu=sb_menu)

        # 统一提醒与专注子菜单 (D3)
        rem_menu = self._make_submenu(menu)
        rem_menu.add_command(label="⏰ 打开「提醒与专注中心」", command=self.reminders.show)
        pomo_label = "⏹ 停止番茄钟专注" if (self.pomodoro_remaining > 0 and self.active_timer_kind == "pomodoro") else "🍅 开启 25 分钟番茄钟"
        rem_menu.add_command(label=pomo_label, command=self.toggle_pomodoro)
        rem_menu.add_separator()
        hyd_var = tk.IntVar(value=int(self.save_data.get("hydration_minutes", 45)))
        self._menu_vars.append(hyd_var)
        for mins, lbl in [(0, "💧 喝水提醒：关闭"), (30, "💧 喝水提醒：每 30 分钟"), (45, "💧 喝水提醒：每 45 分钟"), (60, "💧 喝水提醒：每 60 分钟")]:
            rem_menu.add_radiobutton(label=lbl, variable=hyd_var, value=mins, command=lambda m=mins: self.set_hydration_interval(m))
        menu.add_cascade(label="⏰ 提醒与专注", menu=rem_menu)

        menu.add_command(label="💬 弹出空白聊天气泡 (双击小只芋)", command=self.open_bubble_chat_input)

        # ✨ AI 魔法子菜单（完整聊天窗 / 剪贴板助手 / 摸鱼抓包 / 今日运势签 / 督促待办）
        ai_menu = self._make_submenu(menu)
        ai_menu.add_command(label="🪟 打开 AI 完整聊天窗口", command=self.ai_chat.show)
        ai_menu.add_separator()
        ai_menu.add_command(label="📋 翻译剪贴板内容", command=lambda: self.ai_chat.run_clipboard_magic("translate"))
        ai_menu.add_command(label="📝 总结剪贴板要点 (人形扫描仪)", command=lambda: self.ai_chat.run_clipboard_magic("summarize"))
        ai_menu.add_command(label="💡 解释剪贴板代码 / 报错", command=lambda: self.ai_chat.run_clipboard_magic("explain"))
        ai_menu.add_separator()
        ai_menu.add_command(label="👀 视察我在干嘛 (摸鱼抓包)", command=self.ai_chat.run_screen_peek)
        ai_menu.add_command(label="🔮 抽今日芋友运势签", command=self.ai_chat.run_daily_fortune)
        ai_menu.add_command(label="📌 读取桌面便签催干活", command=self.ai_chat.run_todo_coach)
        ai_menu.add_separator()
        ai_menu.add_command(label="⚙️ 配置自定义大模型 API", command=self.ai_chat.settings.show)
        menu.add_cascade(label="✨ AI 魔法", menu=ai_menu)

        menu.add_command(label="📝 小只芋桌面便签", command=self.notes.show)
        menu.add_command(label="📊 芋友档案 & 面板", command=self.profile.show)

        # B站生态子菜单 (A1)
        bili_menu = self._make_submenu(menu)
        live_lbl = "🔴 前往小只芋直播间 (正在直播!)" if self.live_monitor.is_live else "📺 前往小只芋直播间 (25252667)"
        bili_menu.add_command(label=live_lbl, command=self.open_live_room)
        bili_menu.add_command(label="🏠 前往B站『小只芋』的个人空间", command=self.open_bilibili_space)
        bili_menu.add_separator()
        bili_menu.add_command(label="🔄 立即检查开播状态", command=self.manual_check_live)
        menu.add_cascade(label="🌐 前往B站", menu=bili_menu)

        # 小只芋微博子菜单（主页跳转 + 立即查询 + 手机微博一键扫码登录）
        weibo_menu = self._make_submenu(menu)
        weibo_menu.add_command(label="🐦 打开小只芋微博主页", command=self.open_weibo_profile)
        weibo_menu.add_command(label="🔍 立即查看最新微博", command=self.manual_check_weibo)
        weibo_menu.add_separator()
        login_lbl = (
            f"✅ 已登录微博 ({self.weibo_monitor.config.logged_in_nick}) · 管理"
            if self.weibo_monitor.config.is_logged_in() and self.weibo_monitor.config.logged_in_nick
            else "📱 扫码登录微博 (开启自动推送)"
        )
        weibo_menu.add_command(label=login_lbl, command=self.weibo_settings.show)
        menu.add_cascade(label="🐦 小只芋微博", menu=weibo_menu)

        menu.add_separator()

        # 统一偏好设置子菜单 (D1 + D2 + A2 + A3 + B2)
        pref_menu = self._make_submenu(menu)

        size_menu = self._make_submenu(pref_menu)
        size_menu.add_command(label="小只 (75%)", command=lambda: self.set_scale(0.75))
        size_menu.add_command(label="标准 (100%)", command=lambda: self.set_scale(1.0))
        size_menu.add_command(label="大只芋 (125%)", command=lambda: self.set_scale(1.25))
        pref_menu.add_cascade(label="📏 体型大小", menu=size_menu)

        chat_menu = self._make_submenu(pref_menu)
        chat_var = tk.StringVar(value=self.save_data.get("chatter_mode", "occasional"))
        self._menu_vars.append(chat_var)
        chat_menu.add_radiobutton(label="活泼 (经常聊天)", variable=chat_var, value="active", command=lambda: self.set_chatter_mode("active"))
        chat_menu.add_radiobutton(label="偶尔 (默认推荐)", variable=chat_var, value="occasional", command=lambda: self.set_chatter_mode("occasional"))
        chat_menu.add_radiobutton(label="仅互动时说话 (免打扰)", variable=chat_var, value="off", command=lambda: self.set_chatter_mode("off"))
        pref_menu.add_cascade(label="💬 碎碎念频率", menu=chat_menu)

        audio_menu = self._make_submenu(pref_menu)
        audio_on_var = tk.BooleanVar(value=bool(self.save_data.get("audio_enabled", True)))
        audio_menu.add_checkbutton(label="启用声音", variable=audio_on_var, command=lambda: self.set_audio_enabled(audio_on_var.get()))
        audio_menu.add_separator()
        vol_var = tk.IntVar(value=int(self.save_data.get("audio_volume", 70)))
        self._menu_vars.extend([audio_on_var, vol_var])
        for v in (30, 70, 100):
            audio_menu.add_radiobutton(label=f"音量 {v}%", variable=vol_var, value=v, command=lambda val=v: self.set_audio_volume(val))
        audio_menu.add_separator()
        audio_menu.add_command(label="📂 打开 soundboard/ 声音按钮文件夹", command=self.open_soundboard_folder)
        pref_menu.add_cascade(label="🔊 声音与音量", menu=audio_menu)
        pref_menu.add_command(label="🤖 配置自定义大模型 API", command=self.ai_chat.settings.show)
        pref_menu.add_command(label="📂 打开好感度存档文件夹 (换电脑备份)", command=self.open_data_folder)

        pref_menu.add_separator()
        grav_var = tk.BooleanVar(value=self.save_data["gravity"])
        top_var = tk.BooleanVar(value=self.save_data["topmost"])
        fs_var = tk.BooleanVar(value=self.save_data.get("fullscreen_autohide", True))
        ct_var = tk.BooleanVar(value=self.click_through)
        auto_var = tk.BooleanVar(value=get_autostart_enabled())
        self._menu_vars.extend([grav_var, top_var, fs_var, ct_var, auto_var])
        pref_menu.add_checkbutton(label="🧲 重力落回任务栏", variable=grav_var, command=self.toggle_gravity)
        pref_menu.add_checkbutton(label="📌 窗口始终置顶", variable=top_var, command=self.toggle_topmost)
        pref_menu.add_checkbutton(label="🎮 全屏游戏/视频自动隐身", variable=fs_var, command=self.toggle_fullscreen_autohide)
        pref_menu.add_checkbutton(label="🖱 鼠标穿透模式 (纯观赏不误触)", variable=ct_var, command=self.toggle_click_through)
        pref_menu.add_checkbutton(label="🚀 开机自动启动", variable=auto_var, command=self.toggle_autostart)

        menu.add_cascade(label="⚙️ 偏好设置", menu=pref_menu)
        menu.add_command(label=f"🔄 检查更新 (v{APP_VERSION})", command=self.manual_check_update)
        menu.add_separator()
        menu.add_command(label="👋 让小只芋先回家 (退出)", command=self.quit_app)

        self.menu = menu
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    # ==================== 气泡、粒子与主循环 ====================

    def say(
        self,
        text: str,
        duration_ms: int = 4400,
        on_click: Optional[Callable[[], None]] = None,
        proactive: bool = False,
    ):
        if self.user_hidden or self.hidden_by_fullscreen or self.is_full_muted():
            return
        if proactive and self.is_quiet_muted():
            return
        # 用户正在空白气泡里打字时，不被普通闲聊气泡打断
        if self.bubble.input_mode and on_click is None:
            return
        self.bubble.show(
            text,
            anchor_cx=int(self.x + self.win_w // 2),
            anchor_top_y=int(self.y + self.pad_top),
            duration_ms=duration_ms,
            topmost=self.save_data["topmost"],
            on_click=on_click,
        )

    def spawn_particles(self, symbols: List[str], color: str, count: int = 5):
        cx = self.win_w / 2
        cy = self.pad_top + self.sprite_px * 0.28
        for _ in range(count):
            p = Particle(
                x=cx + random.uniform(-34, 34) * self.scale,
                y=cy + random.uniform(-14, 18) * self.scale,
                text=random.choice(symbols),
                color=color,
                vx=random.uniform(-1.2, 1.2),
                vy=random.uniform(-2.4, -1.1),
                life=random.randint(16, 26),
                size=random.randint(11, 15),
            )
            p.item_id = self.canvas.create_text(
                p.x, p.y, text=p.text, fill=p.color,
                font=("Segoe UI Emoji", p.size, "bold"),
            )
            self.particles.append(p)

    def spawn_footstep_dust(self):
        """散步落地瞬间在脚后跟冒出一小朵轻盈的粉白星尘"""
        dir_sign = 1.0 if self.facing_left else -1.0
        fx = self.win_w / 2 + dir_sign * 22 * self.scale
        fy = self.pad_top + self.sprite_px * 0.90
        p = Particle(
            x=fx + random.uniform(-4, 4) * self.scale,
            y=fy + random.uniform(-3, 2) * self.scale,
            text=random.choice(["·", "✧", "∘"]),
            color=random.choice(["#FFB7CE", "#BFD8FA", "#F59BB8"]),
            vx=dir_sign * random.uniform(0.7, 1.5),
            vy=random.uniform(-1.1, -0.4),
            life=random.randint(10, 16),
            size=random.randint(9, 12),
        )
        p.item_id = self.canvas.create_text(
            p.x, p.y, text=p.text, fill=p.color,
            font=("Segoe UI Emoji", p.size, "bold"),
        )
        self.particles.append(p)

    def _update_particles(self):
        alive: List[Particle] = []
        for p in self.particles:
            p.life -= 1
            if p.life <= 0:
                if p.item_id is not None:
                    self.canvas.delete(p.item_id)
                continue
            p.x += p.vx
            p.y += p.vy
            p.vy *= 0.97
            if p.item_id is not None:
                self.canvas.coords(p.item_id, p.x, p.y)
            alive.append(p)
        self.particles = alive

    def _schedule_chatter(self):
        mode = self.save_data.get("chatter_mode", "occasional")
        if mode == "active":
            delay = random.randint(25_000, 42_000)
        elif mode == "occasional":
            delay = random.randint(75_000, 125_000)
        else:
            delay = 60_000
        self.root.after(delay, self._ambient_chatter_loop)

    def _ambient_chatter_loop(self):
        mode = self.save_data.get("chatter_mode", "occasional")
        if (
            mode != "off"
            and not self.is_quiet_muted()
            and not self.user_hidden
            and not self.hidden_by_fullscreen
            and not self.dragging
            and not self.bubble.visible
            and self.state in ("idle", "walk")
        ):
            prob = 0.65 if mode == "active" else 0.45
            if random.random() < prob:
                form = self.save_data.get("form", "angel")
                if form == "gunner":
                    pool = POKE_QUOTES_GUNNER
                elif form in ("subculture", "hooded"):
                    pool = POKE_QUOTES_SUBCULTURE
                else:
                    pool = IDLE_CHATTER
                self.say(random.choice(pool), duration_ms=4200, proactive=True)
        self._schedule_chatter()

    def _choose_next_ai_state(self):
        now = time.time()
        if self.is_actions_disabled():
            # 静默模式「禁动作」开启：始终保持在原地待机，不自主移动也不自主切换动作
            self.state = "idle"
            self.state_until = now + 15.0
            return
        if self.bubble.input_mode:
            # 用户在气泡里打字时乖乖留在原地等待
            if self.state == "walk":
                self._trigger_turn(False)
            self.state = "idle"
            self.state_until = now + 8.0
            return

        # 情境感知动作频率调度：结合番茄钟专注状态 + 昼夜作息时段
        hour = datetime.datetime.now().hour
        is_late_night = hour >= 23 or hour < 7
        is_morning = 7 <= hour < 10
        is_evening = 19 <= hour < 23

        if self.pomodoro_remaining > 0:
            # 番茄钟/专注倒计时期间：安静陪伴（多看书、少乱跑）
            weights = {
                "idle": 0.42,
                "reading": 0.34,
                "sleepy": 0.10,
                "gaming": 0.04,
                "exclusive": 0.04,
                "walk": 0.06,
            }
        elif is_late_night:
            # 深夜/凌晨：熬夜困困档（多抱玩偶打盹、安静看番茄小说，少乱跑）
            weights = {
                "idle": 0.26,
                "sleepy": 0.26,
                "reading": 0.22,
                "gaming": 0.14,
                "walk": 0.07,
                "exclusive": 0.05,
            }
        elif is_morning:
            # 早安起床期（7:00~9:59，快到10点早播还带点困意）
            weights = {
                "idle": 0.32,
                "sleepy": 0.18,
                "walk": 0.18,
                "reading": 0.14,
                "gaming": 0.10,
                "exclusive": 0.08,
            }
        elif is_evening:
            # 晚间下播黄金档（19:00~22:59：狂打游戏 + 刷番茄小说）
            weights = {
                "gaming": 0.25,
                "idle": 0.24,
                "reading": 0.20,
                "walk": 0.15,
                "exclusive": 0.10,
                "sleepy": 0.06,
            }
        else:
            # 白天元气日常（10:00~18:59）
            weights = {
                "idle": 0.30,
                "walk": 0.22,
                "gaming": 0.20,
                "reading": 0.12,
                "exclusive": 0.11,
                "sleepy": 0.05,
            }

        if not self.walk_enabled:
            weights.pop("walk", None)

        # 防单调连播：刚做完某非待机动作后，下一轮大幅降低重复概率，并略微鼓励回待机缓冲
        prev_state = self.state
        if prev_state in weights and prev_state != "idle":
            weights[prev_state] *= 0.22
            weights["idle"] = weights.get("idle", 0.25) * 1.25

        choices = list(weights.items())
        r = random.random()
        acc = 0.0
        picked = "idle"
        total = sum(w for _, w in choices)
        for st, w in choices:
            acc += w / total
            if r <= acc:
                picked = st
                break

        prev_facing = self.facing_left
        self.state = picked
        if picked in ("idle", "gaming", "exclusive", "walk"):
            self.live2d_tick = 0
        chatter_on = (self.save_data.get("chatter_mode", "occasional") != "off") and (not self.is_quiet_muted())
        if picked == "walk":
            self.vx = random.choice([-1.35, 1.35]) * self.scale
            new_facing = self.vx < 0
            if prev_state != "walk" or new_facing != prev_facing:
                self._trigger_turn(new_facing)
            else:
                self.facing_left = new_facing
            # 丝滑散步：统一 12 秒后停下回到待机
            self.state_until = now + 12.0
        elif picked == "gaming":
            if prev_state == "walk":
                self._trigger_turn(False)
            # 拿手柄打游戏：统一 12 秒后停下回到待机
            self.state_until = now + 12.0
            if chatter_on and not self.bubble.visible and random.random() < 0.45:
                self.say(random.choice(GAMING_QUOTES), duration_ms=4600, proactive=True)
        elif picked == "exclusive":
            if prev_state == "walk":
                self._trigger_turn(False)
            # 造型专属招牌动作：精确播放完整 1 轮后自动回到待机
            self.live2d_tick = 0
            self.state_until = now + 4.0
            if chatter_on and not self.bubble.visible and random.random() < 0.55:
                cur_form = self.save_data.get("form", "angel")
                meta = EXCLUSIVE_ACTION_INFO.get(cur_form, EXCLUSIVE_ACTION_INFO["angel"])
                self.say(random.choice(meta["quotes"]), duration_ms=4600, proactive=True)
        elif picked == "reading":
            if prev_state == "walk":
                self._trigger_turn(False)
            # 看番茄小说：统一 12 秒后停下回到待机
            self.state_until = now + 12.0
            if chatter_on and not self.bubble.visible and random.random() < 0.4:
                self.say(random.choice(READING_QUOTES), duration_ms=4400, proactive=True)
        elif picked == "sleepy":
            if prev_state == "walk":
                self._trigger_turn(False)
            # 抱猫猫玩偶打盹：统一 12 秒后停下回到待机
            self.state_until = now + 12.0
            if chatter_on and not self.bubble.visible and random.random() < 0.35:
                self.say(random.choice(SLEEP_QUOTES), duration_ms=4400, proactive=True)
        else:
            if prev_state == "walk":
                self._trigger_turn(False)
            # 灵动待机：稳重舒缓的陪伴节奏（14~24 秒，约 3.5~6 轮 4 秒待机循环）
            self.state_until = now + random.uniform(14.0, 24.0)

    def _schedule_next_tick(self):
        # 24 FPS (~42ms) 以原生丝滑帧率驱动 Live2D 灵动待机与专属动作动画
        self.root.after(42, self._tick)

    def _tick(self):
        self._drain_ui_queue()
        self.anim_tick += 1
        self.live2d_tick += 1
        now = time.time()

        if self.user_hidden or self.hidden_by_fullscreen:
            self._schedule_next_tick()
            return

        wl, wt, wr, wb = get_work_area()
        ground_y = wb - self.win_h

        # 🛸 外星飞碟空降登场动画
        if self.state == "ufo_arrive":
            dt = now - self.ufo_start_time
            fly_dur = 1.65
            land_dur = 0.55
            if dt < fly_dur:
                u = dt / fly_dur
                ease = 1.0 - (1.0 - u) ** 3
                self.x = self.ufo_from_x + (self.ufo_to_x - self.ufo_from_x) * ease
                hover_wave = math.sin(dt * 8.5) * 10.0 * (1.0 - u * 0.5)
                self.y = self.ufo_from_y + (self.ufo_to_y - 26.0 - self.ufo_from_y) * ease + hover_wave
                # 根据飞行方向微微倾角
                dir_sign = -1.0 if self.ufo_to_x >= self.ufo_from_x else 1.0
                self.ufo_tilt = dir_sign * 10.0 * (1.0 - u * 0.65)
                if self.anim_tick % 2 == 0:
                    self.spawn_particles(["✦", "✧", "★"], "#8CB8F2", count=1)
                self._apply_geometry()
            elif dt < fly_dur + land_dur:
                u = (dt - fly_dur) / land_dur
                ease = 1.0 - (1.0 - u) ** 2
                self.x = self.ufo_to_x
                self.y = (self.ufo_to_y - 26.0) + 26.0 * ease
                self.ufo_tilt *= 0.72
                if self.anim_tick % 3 == 0:
                    self.spawn_particles(["✦", "♡"], "#FF7AA2", count=1)
                self._apply_geometry()
            else:
                self.x = self.ufo_to_x
                self.y = self.ufo_to_y
                self.ufo_tilt = 0.0
                self.state = "idle"
                self.bounce_ticks = 6
                self.state_until = now + random.uniform(12.0, 18.0)
                self._apply_geometry()
                self.spawn_particles(["✦", "♥", "★"], "#FF7AA2", count=7)
                if not self._startup_done:
                    self._startup_done = True
                    self._startup_greeting()
                else:
                    self.say(random.choice(UFO_ARRIVE_QUOTES), duration_ms=4600)

        # 🛸 外星飞碟加速返航退出动画
        elif self.state == "ufo_depart":
            dt = now - self.ufo_start_time
            hover_dur = 0.65
            fly_dur = 1.35
            if dt < hover_dur:
                u = dt / hover_dur
                ease = 1.0 - (1.0 - u) ** 2
                self.x = self.ufo_from_x + math.sin(dt * 12.0) * 5.0
                self.y = self.ufo_from_y - 38.0 * ease
                self.ufo_tilt = math.sin(dt * 10.0) * 5.0
                if self.anim_tick % 3 == 0:
                    self.spawn_particles(["✦", "♡"], "#FF7AA2", count=1)
                self._apply_geometry()
            elif dt < hover_dur + fly_dur:
                u = (dt - hover_dur) / fly_dur
                accel = u ** 2.3
                start_y = self.ufo_from_y - 38.0
                self.x = self.ufo_from_x + (self.ufo_to_x - self.ufo_from_x) * accel
                self.y = start_y + (self.ufo_to_y - start_y) * accel
                dir_sign = -1.0 if self.ufo_to_x >= self.ufo_from_x else 1.0
                self.ufo_tilt = dir_sign * (6.0 + 6.0 * u)
                if self.anim_tick % 2 == 0:
                    self.spawn_particles(["✦", "✧", "★"], "#8CB8F2", count=2)
                self._apply_geometry()
            else:
                # 飞碟飞出屏幕后先隐藏窗口，等待退出语音（如 撤离撤离.MP3）播完再退出进程
                self.bubble.hide()
                self.root.withdraw()
                rem_ms = int((self.ufo_depart_min_end - now) * 1000)
                if rem_ms > 50:
                    self.root.after(rem_ms, self._finalize_quit)
                else:
                    self._finalize_quit()
                return

        elif self.state == "fall":
            self.vy += 2.3
            self.y += self.vy
            if self.y >= ground_y:
                self.y = float(ground_y)
                self.vy = 0.0
                self.state = "idle"
                self.bounce_ticks = 5
                self.state_until = now + random.uniform(12.0, 18.0)
                self.say(random.choice(LAND_QUOTES), duration_ms=2500)
                self._save_progress()
            self._apply_geometry()

        elif self.state == "walk" and not self.dragging:
            if self.turn_ticks <= 0:
                self.x += self.vx
                if self.x <= wl + 4:
                    self.x = float(wl + 4)
                    self.vx = abs(self.vx)
                    self._trigger_turn(False)
                elif self.x >= wr - self.win_w - 4:
                    self.x = float(wr - self.win_w - 4)
                    self.vx = -abs(self.vx)
                    self._trigger_turn(True)
                if self.anim_tick % 12 == 0:
                    self.spawn_footstep_dust()
                self._apply_geometry()
            if now >= self.state_until and self.turn_ticks <= 0:
                self.state = "idle"
                self.live2d_tick = 0
                self._trigger_turn(False)
                self.state_until = now + random.uniform(14.0, 24.0)

        elif not self.dragging and self.state in ("idle", "milktea", "reading", "sleepy", "gaming", "exclusive", "win", "lose"):
            if self.state == "sleepy" and self.anim_tick % 30 == 0:
                self.spawn_particles(["Z", "z"], "#8DA6D9", count=1)
            elif self.state == "win" and self.anim_tick % 16 == 0:
                self.spawn_particles(["★", "♥", "✦", "♪"], "#FF6B9D", count=1)
            elif self.state == "lose" and self.anim_tick % 22 == 0:
                self.spawn_particles(["💦", "·", "💫"], "#8DA6D9", count=1)
            elif self.state == "reading" and self.anim_tick % 24 == 0:
                self.spawn_particles(["✦", "·"], "#F2729B", count=1)
            elif self.state == "milktea" and self.anim_tick % 20 == 0:
                self.spawn_particles(["♡", "✦"], "#FF7AA2", count=1)
            elif self.state == "gaming" and self.anim_tick % 18 == 0:
                self.spawn_particles(["✦", "★", "⚡"], "#FF7AA2", count=1)
            elif self.state == "exclusive":
                if self.anim_tick % 14 == 0:
                    cur_form = self.save_data.get("form", "angel")
                    meta = EXCLUSIVE_ACTION_INFO.get(cur_form, EXCLUSIVE_ACTION_INFO["angel"])
                    self.spawn_particles(meta["ambient_particles"], meta["color"], count=1)
                ex_l2d_key = self._get_live2d_key()
                if ex_l2d_key is not None:
                    # 播放完完整 1 轮（72 帧）后自动切回待机，避免循环播放或中途截断
                    if self.live2d_tick >= len(self.live2d_sequences[ex_l2d_key]):
                        self.state = "idle"
                        self.live2d_tick = 0
                        self.state_until = now + random.uniform(14.0, 24.0)
                elif now >= self.state_until:
                    self.state = "idle"
                    self.live2d_tick = 0
                    self.state_until = now + random.uniform(14.0, 24.0)

            if self.state == "idle" and now >= self.state_until:
                if self.is_actions_disabled():
                    self.state_until = now + 15.0
                else:
                    self._choose_next_ai_state()
            elif self.state != "exclusive" and now >= self.state_until:
                self.state = "idle"
                self.live2d_tick = 0
                self.state_until = now + random.uniform(14.0, 24.0)

        sprite_name = self._get_sprite_key()
        l2d_key = self._get_live2d_key()
        if self.state in ("ufo_arrive", "ufo_depart"):
            idx = int(round(self.ufo_tilt / 4.0)) + 3
            idx = max(0, min(6, idx))
            photo = self._get_animated_photo(sprite_name, self.facing_left, "swing", idx)
        elif self.dragging:
            idx = int(round(self.swing_angle / 4.0)) + 3
            idx = max(0, min(6, idx))
            photo = self._get_animated_photo(self._get_grabbed_sprite_key(), self.facing_left, "swing", idx)
            self.swing_angle *= 0.82
        elif self.bounce_ticks > 0:
            phase = 6 - self.bounce_ticks
            self.bounce_ticks -= 1
            photo = self._get_animated_photo(sprite_name, self.facing_left, "bounce", phase)
        elif self.turn_ticks > 0:
            phase = 5 - self.turn_ticks
            self.turn_ticks -= 1
            if phase == 0:
                t_key = self._get_walk_sprite_key(0) if self.state == "walk" else self._get_front_idle_key()
                photo = self._get_animated_photo(t_key, self.turn_from_facing_left, "turn", phase)
            elif phase in (1, 2):
                # 转身中段自然经过正面朝向，实现左右流畅转头转身
                photo = self._get_animated_photo(self._get_front_idle_key(), False, "turn", phase)
            else:
                t_key = self._get_walk_sprite_key(0) if self.state == "walk" else sprite_name
                photo = self._get_animated_photo(t_key, self.facing_left, "turn", phase)
        elif self.state == "walk":
            if l2d_key is not None:
                frames = self.live2d_sequences[l2d_key]
                photo = self._get_live2d_photo(l2d_key, self.facing_left, self.live2d_tick % len(frames))
            else:
                form = self.save_data.get("form", "angel")
                if form == "hooded":
                    form = "subculture"
                n_walk = max(1, self.walk_frame_counts.get(form, 8))
                phase = (self.anim_tick // 3) % n_walk
                photo = self._get_animated_photo(sprite_name, self.facing_left, "walk", phase)
        elif self.state == "sleepy":
            phase = (self.anim_tick // 6) % 8
            photo = self._get_animated_photo(sprite_name, self.facing_left, "sleep", phase)
        elif self.state == "win":
            phase = (self.anim_tick // 3) % 8
            photo = self._get_animated_photo(sprite_name, self.facing_left, "win", phase)
        elif self.state == "lose":
            phase = (self.anim_tick // 4) % 8
            photo = self._get_animated_photo(sprite_name, self.facing_left, "lose", phase)
        elif l2d_key is not None:
            frames = self.live2d_sequences[l2d_key]
            photo = self._get_live2d_photo(l2d_key, self.facing_left, self.live2d_tick % len(frames))
        else:
            phase = (self.anim_tick // 4) % 8
            photo = self._get_animated_photo(sprite_name, self.facing_left, "breathe", phase)

        self.current_photo = photo
        self.canvas.itemconfig(self.sprite_item, image=photo)
        self._update_particles()
        self._schedule_next_tick()

    def quit_app(self, immediate: bool = False):
        if immediate or self.user_hidden or self.hidden_by_fullscreen:
            self._finalize_quit()
            return
        if self.is_quitting:
            return

        # 退出前先保存真实落点坐标（避免把飞上天后的坐标写进存档）
        if self.state == "ufo_arrive":
            self.x, self.y = self.ufo_to_x, self.ufo_to_y
        self._save_progress()

        self.is_quitting = True
        self.dragging = False
        self.bubble.hide()
        wl, wt, wr, wb = get_work_area()
        self.ufo_from_x = self.x
        self.ufo_from_y = self.y
        mid_x = (wl + wr) / 2.0
        if self.x <= mid_x:
            self.ufo_to_x = min(wr + 60.0, self.x + 560.0)
            self.facing_left = False
        else:
            self.ufo_to_x = max(wl - self.win_w - 60.0, self.x - 560.0)
            self.facing_left = True
        self.ufo_to_y = float(wt - self.win_h - 48)
        self.ufo_start_time = time.time()
        self.ufo_tilt = 0.0
        self.state = "ufo_depart"

        self.say(random.choice(UFO_DEPART_QUOTES), duration_ms=2100)
        self.spawn_particles(["✦", "✧", "★"], "#8CB8F2", count=6)
        exit_ms = self.audio.play_exit_sound()
        if exit_ms <= 0:
            self.audio.play_event("startup", fallback_sfx="pop.wav")
        self.ufo_depart_min_end = time.time() + min(6.0, max(2.0, (exit_ms + 250) / 1000.0))

    def _quit_for_update(self):
        """自动更新覆盖安装前立刻保存并结束整个进程，确保旧版 exe/dll 零残留占用"""
        self._finalize_quit()
        os._exit(0)

    def _finalize_quit(self):
        if not self.is_quitting:
            self._save_progress()
        self.audio.stop()
        if self.tray:
            self.tray.stop()
        try:
            self.notes._save_notes()
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    pet = XiaozhiyuPet()
    pet.run()
