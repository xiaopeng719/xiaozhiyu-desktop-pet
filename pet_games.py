# -*- coding: utf-8 -*-
"""
小只芋桌宠 2.0 · 休闲小游戏模块（柔樱奶白精致画风）
包含：
1. MinesweeperWindow : 小只芋扫雷（初级 9×9 / 中级 16×16 / 高级 30×16 · 首击必安全 · 右键标旗 · 双击/中键快速排雷 · 最佳纪录）
2. GomokuWindow      : 小只芋五子棋（15×15 暖木棋盘 · 认真对弈/轻松陪玩双难度 AI · 落子虚影预览 · 悔棋 · 先后手切换 · 战绩统计）
两款游戏在胜负结束时都会联动桌宠切换对应的开心/委屈专属表情、粒子与人设台词。
"""

import random
import time
import tkinter as tk
from typing import Dict, List, Optional, Set, Tuple

from pet_system import get_work_area
from pet_ui import (
    THEME,
    CardFrame,
    PillButton,
    apply_window_theme,
    get_dpi,
    make_header_card,
)


# ==================== 1. 小只芋扫雷 ====================

MINESWEEPER_DIFFS: Dict[str, Tuple[str, int, int, int]] = {
    "easy": ("初级 9×9", 9, 9, 10),
    "medium": ("中级 16×16", 16, 16, 40),
    "hard": ("高级 30×16", 30, 16, 99),
}

NUM_COLORS: Dict[int, str] = {
    1: "#3E7CC9",
    2: "#2D9358",
    3: "#E0527E",
    4: "#7A52B8",
    5: "#C95B2B",
    6: "#1E8E8E",
    7: "#4A2B3B",
    8: "#8E6E7D",
}


class MinesweeperLogic:
    """纯逻辑扫雷引擎（方便 UI 调用与独立自动化单测）"""

    def __init__(self, cols: int, rows: int, mines: int):
        self.cols = cols
        self.rows = rows
        self.total_mines = mines
        self.mines: Set[Tuple[int, int]] = set()
        self.revealed: Set[Tuple[int, int]] = set()
        self.flags: Set[Tuple[int, int]] = set()
        self.questions: Set[Tuple[int, int]] = set()
        self.adj: Dict[Tuple[int, int], int] = {}
        self.initialized: bool = False
        self.status: str = "ready"  # "ready", "playing", "won", "lost"
        self.exploded: Optional[Tuple[int, int]] = None

    def neighbors(self, c: int, r: int) -> List[Tuple[int, int]]:
        out = []
        for dc in (-1, 0, 1):
            for dr in (-1, 0, 1):
                if dc == 0 and dr == 0:
                    continue
                nc, nr = c + dc, r + dr
                if 0 <= nc < self.cols and 0 <= nr < self.rows:
                    out.append((nc, nr))
        return out

    def _place_mines(self, safe_c: int, safe_r: int):
        forbidden = {(safe_c, safe_r)} | set(self.neighbors(safe_c, safe_r))
        pool = [
            (c, r)
            for c in range(self.cols)
            for r in range(self.rows)
            if (c, r) not in forbidden
        ]
        # 极端情况下格子不足时仅排除首击格子本身
        if len(pool) < self.total_mines:
            pool = [
                (c, r)
                for c in range(self.cols)
                for r in range(self.rows)
                if (c, r) != (safe_c, safe_r)
            ]
        self.mines = set(random.sample(pool, min(self.total_mines, len(pool))))
        self.adj = {}
        for c in range(self.cols):
            for r in range(self.rows):
                if (c, r) in self.mines:
                    self.adj[(c, r)] = -1
                else:
                    self.adj[(c, r)] = sum(1 for nb in self.neighbors(c, r) if nb in self.mines)
        self.initialized = True
        self.status = "playing"

    def reveal(self, c: int, r: int) -> str:
        """翻开指定格子，返回最新游戏状态"""
        if self.status in ("won", "lost"):
            return self.status
        if (c, r) in self.flags or (c, r) in self.revealed:
            return self.status
        if not self.initialized:
            self._place_mines(c, r)

        self.questions.discard((c, r))
        if (c, r) in self.mines:
            self.exploded = (c, r)
            self.status = "lost"
            return self.status

        # BFS 洪泛展开空格
        stack = [(c, r)]
        while stack:
            cur = stack.pop()
            if cur in self.revealed or cur in self.flags or cur in self.mines:
                continue
            self.revealed.add(cur)
            self.questions.discard(cur)
            if self.adj.get(cur, 0) == 0:
                for nb in self.neighbors(*cur):
                    if nb not in self.revealed and nb not in self.flags:
                        stack.append(nb)

        self._check_win()
        return self.status

    def chord(self, c: int, r: int) -> str:
        """双击/中键快速排雷：当周围标旗数等于格子数字时，自动翻开周围其余未翻开格"""
        if self.status != "playing" or (c, r) not in self.revealed:
            return self.status
        need = self.adj.get((c, r), 0)
        if need <= 0:
            return self.status
        nbs = self.neighbors(c, r)
        flagged = sum(1 for nb in nbs if nb in self.flags)
        if flagged != need:
            return self.status
        for nc, nr in nbs:
            if (nc, nr) not in self.flags and (nc, nr) not in self.revealed:
                self.reveal(nc, nr)
                if self.status == "lost":
                    break
        return self.status

    def toggle_flag(self, c: int, r: int):
        """右键循环切换：未翻开 -> 标旗 🚩 -> 问号 ? -> 未翻开"""
        if self.status in ("won", "lost") or (c, r) in self.revealed:
            return
        if (c, r) in self.flags:
            self.flags.remove((c, r))
            self.questions.add((c, r))
        elif (c, r) in self.questions:
            self.questions.remove((c, r))
        else:
            self.flags.add((c, r))

    def _check_win(self):
        safe_total = self.cols * self.rows - len(self.mines)
        if len(self.revealed) >= safe_total:
            self.status = "won"
            self.flags = set(self.mines)


class MinesweeperWindow:
    """小只芋扫雷窗口（初级/中级/高级 · 高速 Canvas 柔樱质感绘制）"""

    def __init__(self, pet):
        self.pet = pet
        self.win: Optional[tk.Toplevel] = None
        self.diff_key: str = "easy"
        self.logic: Optional[MinesweeperLogic] = None
        self.canvas: Optional[tk.Canvas] = None
        self.lbl_mines: Optional[tk.Label] = None
        self.lbl_timer: Optional[tk.Label] = None
        self.lbl_best: Optional[tk.Label] = None
        self.lbl_banner: Optional[tk.Label] = None
        self.diff_btns: Dict[str, PillButton] = {}

        self._dpi: float = 1.0
        self._cell_px: int = 32
        self._hover_cell: Optional[Tuple[int, int]] = None
        self._lmb_down: bool = False
        self._rmb_down: bool = False
        self._chord_active: bool = False
        self._suppress_lmb_release: bool = False
        self._suppress_rmb_release: bool = False
        self._start_ts: Optional[float] = None
        self._elapsed_sec: int = 0
        self._timer_id: Optional[str] = None
        self._result_notified: bool = False

    def show(self, diff_key: Optional[str] = None):
        if diff_key in MINESWEEPER_DIFFS:
            self.diff_key = diff_key
        if self.win and tk.Toplevel.winfo_exists(self.win):
            if diff_key in MINESWEEPER_DIFFS:
                self._start_new_game(diff_key)
            self.win.deiconify()
            self.win.lift()
            return

        win = tk.Toplevel(self.pet.root)
        self.win = win
        win.title("💣 扫雷")
        apply_window_theme(win, icon_path=self.pet.app_dir / "assets" / "app_icon.ico", topmost=True)
        win.resizable(False, False)
        win.protocol("WM_DELETE_WINDOW", self._on_close)

        dpi = get_dpi(win)
        self._dpi = dpi
        pad = int(15 * dpi)

        # 顶部柔粉标题卡
        top = make_header_card(
            win,
            title="💣 扫雷",
            subtitle="左键翻开 · 右键插旗/问号 · 左右键同按(或双击/中键)数字快速排雷 · 首击必安全",
            dpi=dpi,
        )
        top.pack(fill=tk.X, padx=pad, pady=(pad, int(10 * dpi)))

        # 难度切换 + 状态栏
        ctrl = CardFrame(win, padx=int(13 * dpi), pady=int(10 * dpi))
        ctrl.pack(fill=tk.X, padx=pad, pady=(0, int(10 * dpi)))

        diff_row = tk.Frame(ctrl.body, bg=THEME["card"])
        diff_row.pack(fill=tk.X)
        self.diff_btns = {}
        for idx, (dk, (label, _, _, _)) in enumerate(MINESWEEPER_DIFFS.items()):
            b = PillButton(
                diff_row,
                text=label,
                command=lambda k=dk: self._start_new_game(k),
                variant="primary" if dk == self.diff_key else "soft",
                font_size=9,
                bold=True,
                padx=int(11 * dpi),
                pady=int(5 * dpi),
                radius=9,
                parent_bg=THEME["card"],
            )
            b.pack(side=tk.LEFT, padx=(0 if idx == 0 else int(6 * dpi), 0))
            self.diff_btns[dk] = b

        PillButton(
            diff_row,
            text="🔄 再来一局",
            command=lambda: self._start_new_game(self.diff_key),
            variant="ghost",
            font_size=9,
            bold=True,
            padx=int(11 * dpi),
            pady=int(5 * dpi),
            radius=9,
            parent_bg=THEME["card"],
        ).pack(side=tk.RIGHT)

        stat_row = tk.Frame(ctrl.body, bg=THEME["card"])
        stat_row.pack(fill=tk.X, pady=(int(9 * dpi), 0))

        def _make_pill_stat(parent, init_txt, fg=THEME["ink"]):
            box = tk.Frame(
                parent,
                bg=THEME["inset"],
                highlightthickness=1,
                highlightbackground=THEME["inset_border"],
                padx=int(10 * dpi),
                pady=int(4 * dpi),
            )
            box.pack(side=tk.LEFT, padx=(0, int(8 * dpi)))
            lbl = tk.Label(box, text=init_txt, font=(THEME["font"], 9, "bold"), fg=fg, bg=THEME["inset"])
            lbl.pack()
            return lbl

        self.lbl_mines = _make_pill_stat(stat_row, "💣 10", THEME["ink_accent"])
        self.lbl_timer = _make_pill_stat(stat_row, "⏱ 00:00", THEME["ink"])
        self.lbl_best = _make_pill_stat(stat_row, "🏆 最佳：--", THEME["ink_muted"])

        self.lbl_banner = tk.Label(
            stat_row,
            text="点任意方块开始排雷~",
            font=(THEME["font"], 9, "bold"),
            fg=THEME["ink_muted"],
            bg=THEME["card"],
            anchor="e",
        )
        self.lbl_banner.pack(side=tk.RIGHT, fill=tk.X, expand=True)

        # 棋盘柔影卡片
        board_card = CardFrame(win, padx=int(10 * dpi), pady=int(10 * dpi))
        board_card.pack(padx=pad, pady=(0, pad))

        self.canvas = tk.Canvas(
            board_card.body,
            bg="#F6E6EE",
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.canvas.pack()
        self.canvas.bind("<ButtonPress-1>", self._on_left_press)
        self.canvas.bind("<ButtonRelease-1>", self._on_left_release)
        self.canvas.bind("<Double-Button-1>", self._on_chord_click)
        self.canvas.bind("<Button-2>", self._on_chord_click)
        self.canvas.bind("<ButtonPress-3>", self._on_right_press)
        self.canvas.bind("<ButtonRelease-3>", self._on_right_release)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", self._on_leave)

        self._start_new_game(self.diff_key)

    def _compute_cell_size(self, cols: int, rows: int) -> int:
        wl, wt, wr, wb = get_work_area()
        avail_w = max(480, wr - wl - int(110 * self._dpi))
        avail_h = max(360, wb - wt - int(250 * self._dpi))
        if cols <= 10:
            pref = int(38 * self._dpi)
        elif cols <= 16:
            pref = int(28 * self._dpi)
        else:
            pref = int(25 * self._dpi)
        return max(18, min(pref, avail_w // cols, avail_h // rows))

    def _start_new_game(self, diff_key: str):
        self._cancel_timer()
        self.diff_key = diff_key
        _, cols, rows, mines = MINESWEEPER_DIFFS[diff_key]
        self.logic = MinesweeperLogic(cols, rows, mines)
        self._hover_cell = None
        self._lmb_down = False
        self._rmb_down = False
        self._chord_active = False
        self._suppress_lmb_release = False
        self._suppress_rmb_release = False
        self._start_ts = None
        self._elapsed_sec = 0
        self._result_notified = False

        for dk, btn in self.diff_btns.items():
            if btn.winfo_exists():
                btn.config(variant="primary" if dk == diff_key else "soft")

        self._cell_px = self._compute_cell_size(cols, rows)
        cw = cols * self._cell_px + 2
        ch = rows * self._cell_px + 2
        if self.canvas and self.canvas.winfo_exists():
            self.canvas.configure(width=cw, height=ch)

        if self.lbl_banner:
            self.lbl_banner.config(text="小只芋为你加油！点任意方块开始~", fg=THEME["ink_muted"])
        self._update_hud()
        self._redraw_board()
        self._center_window()

    def _center_window(self):
        if not (self.win and tk.Toplevel.winfo_exists(self.win)):
            return
        self.win.update_idletasks()
        wl, wt, wr, wb = get_work_area()
        w = self.win.winfo_reqwidth()
        h = self.win.winfo_reqheight()
        cx = wl + max(8, (wr - wl - w) // 2)
        cy = wt + max(8, (wb - wt - h) // 2)
        self.win.geometry(f"{w}x{h}+{cx}+{cy}")

    def _cancel_timer(self):
        if self._timer_id and self.win and tk.Toplevel.winfo_exists(self.win):
            try:
                self.win.after_cancel(self._timer_id)
            except Exception:
                pass
        self._timer_id = None

    def _tick_timer(self):
        if not (self.win and tk.Toplevel.winfo_exists(self.win)) or not self.logic:
            return
        if self.logic.status == "playing" and self._start_ts is not None:
            self._elapsed_sec = int(time.time() - self._start_ts)
            self._update_hud()
            self._timer_id = self.win.after(250, self._tick_timer)

    def _update_hud(self):
        if not self.logic:
            return
        rem = self.logic.total_mines - len(self.logic.flags)
        if self.lbl_mines:
            self.lbl_mines.config(text=f"💣 剩余 {rem}")
        mm, ss = divmod(self._elapsed_sec, 60)
        if self.lbl_timer:
            self.lbl_timer.config(text=f"⏱ {mm:02d}:{ss:02d}")
        best_map = self.pet.save_data.get("minesweeper_best", {})
        best_val = best_map.get(self.diff_key) if isinstance(best_map, dict) else None
        if self.lbl_best:
            if isinstance(best_val, (int, float)) and best_val > 0:
                bm, bs = divmod(int(best_val), 60)
                self.lbl_best.config(text=f"🏆 最佳 {bm:02d}:{bs:02d}")
            else:
                self.lbl_best.config(text="🏆 最佳 --:--")

    def _cell_at(self, event) -> Optional[Tuple[int, int]]:
        if not self.logic:
            return None
        c = (event.x - 1) // self._cell_px
        r = (event.y - 1) // self._cell_px
        if 0 <= c < self.logic.cols and 0 <= r < self.logic.rows:
            return (int(c), int(r))
        return None

    def _on_motion(self, event):
        cell = self._cell_at(event)
        if cell != self._hover_cell:
            self._hover_cell = cell
            self._redraw_board()

    def _on_leave(self, _event):
        changed = self._hover_cell is not None or self._chord_active
        self._hover_cell = None
        self._lmb_down = False
        self._rmb_down = False
        self._chord_active = False
        self._suppress_lmb_release = False
        self._suppress_rmb_release = False
        if changed:
            self._redraw_board()

    def _ensure_timer_started(self):
        if self._start_ts is None and self.logic and self.logic.status == "playing":
            self._start_ts = time.time()
            self._tick_timer()

    def _chord_preview_cells(self) -> Set[Tuple[int, int]]:
        """左右键同时按住时，返回周围 3×3 待探开的未翻开无旗格子集合（提供经典按下凹陷反馈）"""
        if not (self._chord_active and self._hover_cell and self.logic and self.logic.status in ("ready", "playing")):
            return set()
        cells = set()
        for pos in [self._hover_cell] + self.logic.neighbors(*self._hover_cell):
            if pos not in self.logic.revealed and pos not in self.logic.flags:
                cells.add(pos)
        return cells

    def _on_left_press(self, event):
        self._lmb_down = True
        self._hover_cell = self._cell_at(event)
        if self._rmb_down:
            self._chord_active = True
            self._suppress_lmb_release = True
            self._suppress_rmb_release = True
            self._redraw_board()

    def _on_left_release(self, event):
        cell = self._cell_at(event)
        was_chord = self._chord_active
        suppress = self._suppress_lmb_release
        self._lmb_down = False
        self._suppress_lmb_release = False
        if not self.logic:
            self._chord_active = False
            return
        if was_chord:
            self._chord_active = False
            if cell:
                self.logic.chord(*cell)
            self._after_move()
            return
        if suppress or not cell:
            self._redraw_board()
            return
        self.logic.reveal(*cell)
        self._ensure_timer_started()
        self._after_move()

    def _on_chord_click(self, event):
        cell = self._cell_at(event)
        if not cell or not self.logic:
            return
        self.logic.chord(*cell)
        self._after_move()

    def _on_right_press(self, event):
        self._rmb_down = True
        cell = self._cell_at(event)
        self._hover_cell = cell
        if not cell or not self.logic:
            return
        if self._lmb_down:
            self._chord_active = True
            self._suppress_lmb_release = True
            self._suppress_rmb_release = True
            self._redraw_board()
            return
        # 未按住左键且点击的是未翻开格：立即响应插旗/问号；若点击已翻开数字则等待可能紧随的左键组合
        if cell not in self.logic.revealed:
            self.logic.toggle_flag(*cell)
            self._suppress_rmb_release = True
            self._update_hud()
            self._redraw_board()

    def _on_right_release(self, event):
        cell = self._cell_at(event)
        was_chord = self._chord_active
        self._rmb_down = False
        self._suppress_rmb_release = False
        if not self.logic:
            self._chord_active = False
            return
        if was_chord:
            self._chord_active = False
            if cell:
                self.logic.chord(*cell)
            self._after_move()
            return
        self._redraw_board()

    def _after_move(self):
        self._update_hud()
        self._redraw_board()
        if not self.logic or self._result_notified:
            return
        if self.logic.status == "won":
            self._result_notified = True
            self._cancel_timer()
            elapsed = max(1, int(time.time() - self._start_ts)) if self._start_ts else 1
            self._elapsed_sec = elapsed
            best_map = self.pet.save_data.setdefault("minesweeper_best", {})
            prev = best_map.get(self.diff_key)
            is_record = prev is None or elapsed < prev
            if is_record:
                best_map[self.diff_key] = elapsed
                self.pet._save_progress()
            self._update_hud()
            diff_label = MINESWEEPER_DIFFS[self.diff_key][0]
            rec_txt = "（刷新纪录！）" if is_record else ""
            if self.lbl_banner:
                self.lbl_banner.config(text=f"🎉 通关成功！用时 {elapsed} 秒 {rec_txt}", fg=THEME["ok_fg"])
            self.pet.on_game_result("minesweeper", "win", detail=f"{diff_label} · {elapsed}秒{rec_txt}")
        elif self.logic.status == "lost":
            self._result_notified = True
            self._cancel_timer()
            diff_label = MINESWEEPER_DIFFS[self.diff_key][0]
            if self.lbl_banner:
                self.lbl_banner.config(text="💥 轰隆！踩到地雷啦，点右上角再来一局~", fg=THEME["danger_fg"])
            self.pet.on_game_result("minesweeper", "lose", detail=diff_label)

    def _redraw_board(self):
        if not (self.canvas and self.canvas.winfo_exists() and self.logic):
            return
        cv = self.canvas
        cv.delete("all")
        lg = self.logic
        cs = self._cell_px
        num_font = (THEME["font"], max(9, int(cs * 0.44)), "bold")
        sym_font = (THEME["font"], max(9, int(cs * 0.46)), "bold")
        chord_preview = self._chord_preview_cells()

        for r in range(lg.rows):
            for c in range(lg.cols):
                x1 = 1 + c * cs
                y1 = 1 + r * cs
                x2 = x1 + cs - 1
                y2 = y1 + cs - 1
                cx = (x1 + x2) / 2.0
                cy = (y1 + y2) / 2.0
                pos = (c, r)

                if pos in lg.revealed:
                    cv.create_rectangle(x1, y1, x2, y2, fill="#FFFCFD", outline="#F0DCE5", width=1)
                    n = lg.adj.get(pos, 0)
                    if n > 0:
                        cv.create_text(cx, cy, text=str(n), font=num_font, fill=NUM_COLORS.get(n, THEME["ink"]))
                elif lg.status == "lost" and pos in lg.mines:
                    is_boom = pos == lg.exploded
                    bg = "#FFD2DF" if is_boom else "#FFF0F5"
                    cv.create_rectangle(x1, y1, x2, y2, fill=bg, outline="#E89CB6" if is_boom else "#F0DCE5", width=1)
                    # 绘制精致圆雷图标
                    rad = max(4, cs * 0.24)
                    cv.create_oval(cx - rad, cy - rad, cx + rad, cy + rad, fill="#D93866" if is_boom else "#4A2A38", outline="")
                    cv.create_oval(cx - rad * 0.55, cy - rad * 0.55, cx - rad * 0.15, cy - rad * 0.15, fill="#FFFFFF", outline="")
                    if is_boom:
                        cv.create_oval(cx - rad * 1.45, cy - rad * 1.45, cx + rad * 1.45, cy + rad * 1.45, outline="#E86390", width=1.5)
                elif pos in chord_preview:
                    # 左右键同按时的经典凹陷预览态
                    cv.create_rectangle(x1, y1, x2, y2, fill="#FFF2F7", outline="#E8B8CA", width=1)
                    if pos in lg.questions:
                        cv.create_text(cx, cy, text="?", font=sym_font, fill="#A56882")
                else:
                    is_hov = (pos == self._hover_cell) and lg.status in ("ready", "playing")
                    fill = "#FFE1ED" if is_hov else "#FBEAF1"
                    border = "#E9A5BF" if is_hov else "#EBCAD8"
                    cv.create_rectangle(x1 + 0.5, y1 + 0.5, x2 - 0.5, y2 - 0.5, fill=fill, outline=border, width=1)
                    # 顶部柔和瓷光细线
                    cv.create_line(x1 + 2, y1 + 1.5, x2 - 2, y1 + 1.5, fill="#FFFFFF", width=1)

                    if pos in lg.flags:
                        if lg.status == "lost" and pos not in lg.mines:
                            # 标错的旗子用醒目叉号标出
                            cv.create_text(cx, cy, text="✕", font=sym_font, fill="#D6285A")
                        else:
                            # 绘制精致樱红小旗
                            pole_x = cx - cs * 0.14
                            top_y = cy - cs * 0.27
                            bot_y = cy + cs * 0.27
                            cv.create_line(pole_x, top_y, pole_x, bot_y, fill="#5C3A49", width=max(1.5, cs * 0.06))
                            cv.create_polygon(
                                pole_x, top_y,
                                pole_x + cs * 0.36, top_y + cs * 0.14,
                                pole_x, top_y + cs * 0.28,
                                fill="#E85384",
                                outline="",
                            )
                            cv.create_line(pole_x - cs * 0.12, bot_y, pole_x + cs * 0.16, bot_y, fill="#5C3A49", width=max(1.5, cs * 0.06))
                    elif pos in lg.questions:
                        cv.create_text(cx, cy, text="?", font=sym_font, fill="#A56882")

    def _on_close(self):
        self._cancel_timer()
        if self.win and tk.Toplevel.winfo_exists(self.win):
            self.win.destroy()
        self.win = None


# ==================== 2. 小只芋五子棋 ====================

BOARD_N = 15
DIRS = ((1, 0), (0, 1), (1, 1), (1, -1))


class GomokuEngine:
    """15×15 五子棋规则与战术启发式 AI 引擎"""

    def __init__(self, size: int = BOARD_N):
        self.size = size
        self.board: List[List[int]] = [[0] * size for _ in range(size)]  # 0空, 1黑, 2白
        self.history: List[Tuple[int, int, int]] = []
        self.winner: int = 0  # 0未结束, 1黑胜, 2白胜, 3平局
        self.win_line: List[Tuple[int, int]] = []

    def reset(self):
        self.board = [[0] * self.size for _ in range(self.size)]
        self.history.clear()
        self.winner = 0
        self.win_line.clear()

    def place(self, r: int, c: int, player: int) -> bool:
        if self.winner != 0 or not (0 <= r < self.size and 0 <= c < self.size):
            return False
        if self.board[r][c] != 0:
            return False
        self.board[r][c] = player
        self.history.append((r, c, player))
        line = self._find_win_line(r, c, player)
        if line:
            self.winner = player
            self.win_line = line
        elif len(self.history) >= self.size * self.size:
            self.winner = 3
        return True

    def undo_pair(self) -> int:
        """撤回最近两步（玩家 + AI 一整轮），返回实际撤回步数"""
        if self.winner != 0 and not self.history:
            return 0
        count = 0
        for _ in range(2):
            if not self.history:
                break
            r, c, _ = self.history.pop()
            self.board[r][c] = 0
            count += 1
        self.winner = 0
        self.win_line.clear()
        return count

    def _find_win_line(self, r: int, c: int, player: int) -> List[Tuple[int, int]]:
        for dr, dc in DIRS:
            pts = [(r, c)]
            nr, nc = r + dr, c + dc
            while 0 <= nr < self.size and 0 <= nc < self.size and self.board[nr][nc] == player:
                pts.append((nr, nc))
                nr += dr
                nc += dc
            nr, nc = r - dr, c - dc
            while 0 <= nr < self.size and 0 <= nc < self.size and self.board[nr][nc] == player:
                pts.insert(0, (nr, nc))
                nr -= dr
                nc -= dc
            if len(pts) >= 5:
                return pts[:5]
        return []

    def _candidate_moves(self) -> List[Tuple[int, int]]:
        if not self.history:
            mid = self.size // 2
            return [(mid, mid)]
        cand: Set[Tuple[int, int]] = set()
        for r in range(self.size):
            for c in range(self.size):
                if self.board[r][c] != 0:
                    for dr in range(-2, 3):
                        for dc in range(-2, 3):
                            nr, nc = r + dr, c + dc
                            if 0 <= nr < self.size and 0 <= nc < self.size and self.board[nr][nc] == 0:
                                cand.add((nr, nc))
        return list(cand)

    def _eval_point_for(self, r: int, c: int, player: int) -> int:
        """评估在 (r, c) 落子后对 player 形成的棋型分值（含跳活三/双三/冲四组合）"""
        total = 0
        live_threes = 0
        rush_fours = 0
        mid = self.size // 2

        for dr, dc in DIRS:
            # 沿正反两个方向扫描，兼容 1 格跳连（如 X_XX）
            cnt = 1
            open_ends = 0
            jump_cnt_pos = 0
            jump_cnt_neg = 0

            # 正向
            nr, nc = r + dr, c + dc
            while 0 <= nr < self.size and 0 <= nc < self.size and self.board[nr][nc] == player:
                cnt += 1
                nr += dr
                nc += dc
            if 0 <= nr < self.size and 0 <= nc < self.size and self.board[nr][nc] == 0:
                open_ends += 1
                jr, jc = nr + dr, nc + dc
                while 0 <= jr < self.size and 0 <= jc < self.size and self.board[jr][jc] == player:
                    jump_cnt_pos += 1
                    jr += dr
                    jc += dc

            # 反向
            nr, nc = r - dr, c - dc
            while 0 <= nr < self.size and 0 <= nc < self.size and self.board[nr][nc] == player:
                cnt += 1
                nr -= dr
                nc -= dc
            if 0 <= nr < self.size and 0 <= nc < self.size and self.board[nr][nc] == 0:
                open_ends += 1
                jr, jc = nr - dr, nc - dc
                while 0 <= jr < self.size and 0 <= jc < self.size and self.board[jr][jc] == player:
                    jump_cnt_neg += 1
                    jr -= dr
                    jc -= dc

            if cnt >= 5:
                return 1_000_000
            if cnt == 4:
                if open_ends == 2:
                    total += 160_000
                    rush_fours += 2
                elif open_ends == 1:
                    total += 22_000
                    rush_fours += 1
            elif cnt == 3:
                if open_ends == 2:
                    total += 16_000
                    live_threes += 1
                elif open_ends == 1:
                    total += 1_800
            elif cnt == 2:
                if open_ends == 2:
                    total += 1_400
                elif open_ends == 1:
                    total += 220
            elif cnt == 1 and open_ends == 2:
                total += 45

            # 跳四 / 跳活三识别（例如 O_OOO 或 O_OO）
            best_jump = max(jump_cnt_pos, jump_cnt_neg)
            if best_jump > 0:
                eff = cnt + best_jump
                if eff >= 4:
                    total += 19_000
                    rush_fours += 1
                elif eff == 3 and open_ends == 2:
                    total += 9_500
                    live_threes += 1

        # 组合杀棋加权（双活三 / 冲四活三 / 双冲四）
        if rush_fours >= 2:
            total += 95_000
        elif rush_fours >= 1 and live_threes >= 1:
            total += 85_000
        elif live_threes >= 2:
            total += 65_000

        # 轻度天元中心偏好
        dist = abs(r - mid) + abs(c - mid)
        total += max(0, 14 - dist) * 6
        return total

    def choose_ai_move(self, ai_player: int, mode: str = "normal") -> Optional[Tuple[int, int]]:
        cands = self._candidate_moves()
        if not cands:
            return None
        opp = 3 - ai_player

        scored = []
        for r, c in cands:
            atk = self._eval_point_for(r, c, ai_player)
            if atk >= 1_000_000:
                return (r, c)
            dfn = self._eval_point_for(r, c, opp)
            # 略偏主动进攻，同时绝不漏防对手必胜/活四/双三
            if dfn >= 1_000_000:
                comb = 900_000 + atk
            else:
                comb = int(atk * 1.08 + dfn * 1.0)
            scored.append((comb, atk, dfn, r, c))

        scored.sort(reverse=True)

        # 若存在绝对必防（对手成五），立即堵截
        if scored[0][2] >= 1_000_000:
            return (scored[0][3], scored[0][4])

        if mode == "casual":
            # 轻松陪玩：在顶尖几个好点中略带可爱随机感（但不会放过活四必杀）
            if scored[0][0] >= 120_000:
                return (scored[0][3], scored[0][4])
            top_k = scored[: min(4, len(scored))]
            weights = [max(1, s[0]) for s in top_k]
            picked = random.choices(top_k, weights=weights, k=1)[0]
            return (picked[3], picked[4])

        # 认真对弈：对前 8 个高分候选点做 2 层战术前瞻（避免走入对手反杀）
        best_move = (scored[0][3], scored[0][4])
        best_val = -10**12
        for comb, atk, dfn, r, c in scored[:8]:
            self.board[r][c] = ai_player
            # 检查对手在局部的最佳反击威胁
            opp_best = 0
            local_cands = set()
            for _, _, _, cr, cc in scored[:12]:
                if self.board[cr][cc] == 0:
                    local_cands.add((cr, cc))
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    nr, nc = r + dr, c + dc
                    if 0 <= nr < self.size and 0 <= nc < self.size and self.board[nr][nc] == 0:
                        local_cands.add((nr, nc))
            for or_, oc in local_cands:
                sc = self._eval_point_for(or_, oc, opp)
                if sc > opp_best:
                    opp_best = sc
                    if opp_best >= 1_000_000:
                        break
            self.board[r][c] = 0

            val = comb - int(opp_best * 0.72)
            if val > best_val:
                best_val = val
                best_move = (r, c)
        return best_move


class GomokuWindow:
    """小只芋五子棋窗口（15×15 暖木棋盘 + 双难度 AI + 胜负联动桌宠表情）"""

    def __init__(self, pet):
        self.pet = pet
        self.win: Optional[tk.Toplevel] = None
        self.engine = GomokuEngine(BOARD_N)
        self.canvas: Optional[tk.Canvas] = None
        self.lbl_turn: Optional[tk.Label] = None
        self.lbl_score: Optional[tk.Label] = None
        self.mode_btns: Dict[str, PillButton] = {}
        self.btn_side: Optional[PillButton] = None

        self.ai_mode: str = "normal"  # "normal" 认真对弈 / "casual" 轻松陪玩
        self.human_player: int = 1    # 1黑(先手) / 2白(后手)
        self.current_turn: int = 1
        self._thinking: bool = False
        self._hover_rc: Optional[Tuple[int, int]] = None
        self._dpi: float = 1.0
        self._cell_px: int = 30
        self._margin: int = 24
        self._ai_after_id: Optional[str] = None

    def show(self):
        if self.win and tk.Toplevel.winfo_exists(self.win):
            self._update_score_label()
            self.win.deiconify()
            self.win.lift()
            return

        win = tk.Toplevel(self.pet.root)
        self.win = win
        win.title("⚫⚪ 五子棋")
        apply_window_theme(win, icon_path=self.pet.app_dir / "assets" / "app_icon.ico", topmost=True)
        win.resizable(False, False)
        win.protocol("WM_DELETE_WINDOW", self._on_close)

        dpi = get_dpi(win)
        self._dpi = dpi
        pad = int(15 * dpi)

        # 顶部柔樱标题卡
        top = make_header_card(
            win,
            title="⚫⚪ 五子棋（15×15 人机对弈）",
            subtitle="赢了看小只芋不服气嘟嘴，输了看芋少得意叉腰！随时支持悔棋与切换先后手",
            dpi=dpi,
        )
        top.pack(fill=tk.X, padx=pad, pady=(pad, int(10 * dpi)))

        # 控制栏卡片
        ctrl = CardFrame(win, padx=int(13 * dpi), pady=int(10 * dpi))
        ctrl.pack(fill=tk.X, padx=pad, pady=(0, int(10 * dpi)))

        row1 = tk.Frame(ctrl.body, bg=THEME["card"])
        row1.pack(fill=tk.X)
        self.mode_btns = {}
        for idx, (mk, lbl) in enumerate([("normal", "🔥 认真对弈"), ("casual", "🌸 轻松陪玩")]):
            b = PillButton(
                row1,
                text=lbl,
                command=lambda m=mk: self._set_mode(m),
                variant="primary" if mk == self.ai_mode else "soft",
                font_size=9,
                bold=True,
                padx=int(10 * dpi),
                pady=int(5 * dpi),
                radius=9,
                parent_bg=THEME["card"],
            )
            b.pack(side=tk.LEFT, padx=(0 if idx == 0 else int(6 * dpi), 0))
            self.mode_btns[mk] = b

        PillButton(
            row1,
            text="🔄 新开一局",
            command=self._restart,
            variant="ghost",
            font_size=9,
            bold=True,
            padx=int(10 * dpi),
            pady=int(5 * dpi),
            radius=9,
            parent_bg=THEME["card"],
        ).pack(side=tk.RIGHT)

        PillButton(
            row1,
            text="↩ 悔棋",
            command=self._undo,
            variant="soft",
            font_size=9,
            bold=True,
            padx=int(10 * dpi),
            pady=int(5 * dpi),
            radius=9,
            parent_bg=THEME["card"],
        ).pack(side=tk.RIGHT, padx=(0, int(6 * dpi)))

        self.btn_side = PillButton(
            row1,
            text="⚫ 执黑先行",
            command=self._toggle_side,
            variant="warm",
            font_size=9,
            bold=True,
            padx=int(10 * dpi),
            pady=int(5 * dpi),
            radius=9,
            parent_bg=THEME["card"],
        )
        self.btn_side.pack(side=tk.RIGHT, padx=(0, int(6 * dpi)))

        row2 = tk.Frame(ctrl.body, bg=THEME["card"])
        row2.pack(fill=tk.X, pady=(int(9 * dpi), 0))

        score_box = tk.Frame(
            row2,
            bg=THEME["inset"],
            highlightthickness=1,
            highlightbackground=THEME["inset_border"],
            padx=int(10 * dpi),
            pady=int(4 * dpi),
        )
        score_box.pack(side=tk.LEFT)
        self.lbl_score = tk.Label(
            score_box,
            text="",
            font=(THEME["font"], 8, "bold"),
            fg=THEME["ink_body"],
            bg=THEME["inset"],
        )
        self.lbl_score.pack()

        self.lbl_turn = tk.Label(
            row2,
            text="",
            font=(THEME["font"], 9, "bold"),
            fg=THEME["ink_accent"],
            bg=THEME["card"],
            anchor="e",
        )
        self.lbl_turn.pack(side=tk.RIGHT, fill=tk.X, expand=True)

        # 棋盘柔影卡
        wl, wt, wr, wb = get_work_area()
        avail = min(wr - wl - int(120 * dpi), wb - wt - int(260 * dpi))
        self._cell_px = max(22, min(int(31 * dpi), (avail - int(48 * dpi)) // (BOARD_N - 1)))
        self._margin = int(22 * dpi)
        board_px = self._margin * 2 + self._cell_px * (BOARD_N - 1)

        board_card = CardFrame(win, padx=int(10 * dpi), pady=int(10 * dpi))
        board_card.pack(padx=pad, pady=(0, pad))

        self.canvas = tk.Canvas(
            board_card.body,
            width=board_px,
            height=board_px,
            bg="#FBF0E4",
            highlightthickness=1,
            highlightbackground="#E6C9B5",
            bd=0,
            cursor="hand2",
        )
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", self._on_leave)

        self._update_score_label()
        self._restart()

        win.update_idletasks()
        w = win.winfo_reqwidth()
        h = win.winfo_reqheight()
        cx = wl + max(8, (wr - wl - w) // 2)
        cy = wt + max(8, (wb - wt - h) // 2)
        win.geometry(f"{w}x{h}+{cx}+{cy}")

    def _cancel_ai(self):
        if self._ai_after_id and self.win and tk.Toplevel.winfo_exists(self.win):
            try:
                self.win.after_cancel(self._ai_after_id)
            except Exception:
                pass
        self._ai_after_id = None
        self._thinking = False

    def _set_mode(self, mode: str):
        self.ai_mode = mode
        for mk, btn in self.mode_btns.items():
            if btn.winfo_exists():
                btn.config(variant="primary" if mk == mode else "soft")
        if self.lbl_turn and self.engine.winner == 0 and not self._thinking:
            txt = "🔥 已切换「认真对弈」，轮到芋友落子~" if mode == "normal" else "🌸 已切换「轻松陪玩」，轮到芋友落子~"
            self.lbl_turn.config(text=txt, fg=THEME["ink_accent"])

    def _toggle_side(self):
        self.human_player = 2 if self.human_player == 1 else 1
        if self.btn_side and self.btn_side.winfo_exists():
            self.btn_side.config(text="⚫ 执黑先行" if self.human_player == 1 else "⚪ 执白后手")
        self._restart()

    def _restart(self):
        self._cancel_ai()
        self.engine.reset()
        self.current_turn = 1
        self._hover_rc = None
        self._redraw()
        if self.human_player == 1:
            if self.lbl_turn:
                self.lbl_turn.config(text="⚫ 轮到芋友落子（黑棋先手）", fg=THEME["ink_accent"])
        else:
            if self.lbl_turn:
                self.lbl_turn.config(text="🤔 小只芋执黑先落子…", fg=THEME["ink_muted"])
            self._schedule_ai_move()

    def _undo(self):
        if self._thinking or not self.engine.history:
            return
        # 若刚下完 1 步且是 AI 先手时，避免把 AI 第一步也撤没了后卡住
        if self.human_player == 2 and len(self.engine.history) <= 1:
            return
        self.engine.undo_pair()
        self.current_turn = self.human_player
        if self.lbl_turn:
            sym = "⚫" if self.human_player == 1 else "⚪"
            self.lbl_turn.config(text=f"↩ 已悔棋，{sym} 请芋友重新落子~", fg=THEME["ink_accent"])
        self._redraw()

    def _update_score_label(self):
        if not self.lbl_score:
            return
        w_cnt = int(self.pet.save_data.get("gomoku_wins", 0))
        l_cnt = int(self.pet.save_data.get("gomoku_losses", 0))
        self.lbl_score.config(text=f"🏆 战绩：芋友 {w_cnt} 胜 · 小只芋 {l_cnt} 胜")

    def _rc_at(self, event) -> Optional[Tuple[int, int]]:
        c = int(round((event.x - self._margin) / self._cell_px))
        r = int(round((event.y - self._margin) / self._cell_px))
        if 0 <= r < BOARD_N and 0 <= c < BOARD_N:
            px = self._margin + c * self._cell_px
            py = self._margin + r * self._cell_px
            if abs(event.x - px) <= self._cell_px * 0.48 and abs(event.y - py) <= self._cell_px * 0.48:
                return (r, c)
        return None

    def _on_motion(self, event):
        if self._thinking or self.engine.winner != 0 or self.current_turn != self.human_player:
            if self._hover_rc is not None:
                self._hover_rc = None
                self._redraw()
            return
        rc = self._rc_at(event)
        if rc and self.engine.board[rc[0]][rc[1]] != 0:
            rc = None
        if rc != self._hover_rc:
            self._hover_rc = rc
            self._redraw()

    def _on_leave(self, _event):
        if self._hover_rc is not None:
            self._hover_rc = None
            self._redraw()

    def _on_click(self, event):
        if self._thinking or self.engine.winner != 0 or self.current_turn != self.human_player:
            return
        rc = self._rc_at(event)
        if not rc:
            return
        if not self.engine.place(rc[0], rc[1], self.human_player):
            return
        self._hover_rc = None
        self._redraw()
        if self._check_game_over():
            return
        self.current_turn = 3 - self.human_player
        self._schedule_ai_move()

    def _schedule_ai_move(self):
        self._thinking = True
        if self.lbl_turn:
            self.lbl_turn.config(text="🤔 小只芋正在托腮思考落子…", fg=THEME["ink_muted"])
        if self.win and tk.Toplevel.winfo_exists(self.win):
            self._ai_after_id = self.win.after(260, self._run_ai_move)

    def _run_ai_move(self):
        self._ai_after_id = None
        if not (self.win and tk.Toplevel.winfo_exists(self.win)) or self.engine.winner != 0:
            self._thinking = False
            return
        ai_player = 3 - self.human_player
        mv = self.engine.choose_ai_move(ai_player, mode=self.ai_mode)
        self._thinking = False
        if mv:
            self.engine.place(mv[0], mv[1], ai_player)
            self._redraw()
            if self._check_game_over():
                return
        self.current_turn = self.human_player
        if self.lbl_turn:
            sym = "⚫" if self.human_player == 1 else "⚪"
            self.lbl_turn.config(text=f"{sym} 轮到芋友落子~", fg=THEME["ink_accent"])

    def _check_game_over(self) -> bool:
        w = self.engine.winner
        if w == 0:
            return False
        if w == self.human_player:
            self.pet.save_data["gomoku_wins"] = int(self.pet.save_data.get("gomoku_wins", 0)) + 1
            self.pet._save_progress()
            self._update_score_label()
            if self.lbl_turn:
                self.lbl_turn.config(text="🎉 五子连珠！芋友赢啦，小只芋气鼓鼓中~", fg=THEME["ok_fg"])
            self.pet.on_game_result("gomoku", "user_win")
        elif w == 3 - self.human_player:
            self.pet.save_data["gomoku_losses"] = int(self.pet.save_data.get("gomoku_losses", 0)) + 1
            self.pet._save_progress()
            self._update_score_label()
            if self.lbl_turn:
                self.lbl_turn.config(text="😆 小只芋五子连珠获胜！芋少得意叉腰~", fg=THEME["danger_fg"])
            self.pet.on_game_result("gomoku", "pet_win")
        else:
            if self.lbl_turn:
                self.lbl_turn.config(text="🤝 棋盘落满平局！旗鼓相当~", fg=THEME["ink_muted"])
            self.pet.on_game_result("gomoku", "draw")
        return True

    def _redraw(self):
        if not (self.canvas and self.canvas.winfo_exists()):
            return
        cv = self.canvas
        cv.delete("all")
        m = self._margin
        cs = self._cell_px
        end = m + cs * (BOARD_N - 1)

        # 暖木棋盘线条
        for i in range(BOARD_N):
            p = m + i * cs
            w = 1.5 if i in (0, BOARD_N - 1) else 1
            cv.create_line(m, p, end, p, fill="#C7A591", width=w)
            cv.create_line(p, m, p, end, fill="#C7A591", width=w)

        # 天元与四星位
        sr = max(2.5, cs * 0.11)
        for r, c in ((3, 3), (3, 11), (7, 7), (11, 3), (11, 11)):
            px, py = m + c * cs, m + r * cs
            cv.create_oval(px - sr, py - sr, px + sr, py + sr, fill="#A57E69", outline="")

        # 悬停落子虚影提示
        if self._hover_rc and self.engine.winner == 0:
            hr, hc = self._hover_rc
            px, py = m + hc * cs, m + hr * cs
            rad = cs * 0.42
            col = "#4A2B3B" if self.human_player == 1 else "#D488A5"
            cv.create_oval(px - rad, py - rad, px + rad, py + rad, outline=col, width=1.5, dash=(3, 2))

        # 棋子绘制
        rad = cs * 0.42
        last_rc = (self.engine.history[-1][0], self.engine.history[-1][1]) if self.engine.history else None
        win_set = set(self.engine.win_line)

        for r in range(BOARD_N):
            for c in range(BOARD_N):
                v = self.engine.board[r][c]
                if v == 0:
                    continue
                px, py = m + c * cs, m + r * cs
                # 柔影
                cv.create_oval(
                    px - rad + 1.5, py - rad + 2, px + rad + 1.5, py + rad + 2,
                    fill="#DFC6B5", outline="",
                )
                if v == 1:
                    # 温润梅子黑棋 + 高光
                    cv.create_oval(px - rad, py - rad, px + rad, py + rad, fill="#35222C", outline="#23141C", width=1)
                    cv.create_oval(
                        px - rad * 0.52, py - rad * 0.56, px - rad * 0.05, py - rad * 0.12,
                        fill="#785E6C", outline="",
                    )
                else:
                    # 柔白珍珠棋 + 柔光边框
                    cv.create_oval(px - rad, py - rad, px + rad, py + rad, fill="#FFFFFF", outline="#CEB7C2", width=1.2)
                    cv.create_oval(
                        px - rad * 0.5, py - rad * 0.55, px - rad * 0.08, py - rad * 0.15,
                        fill="#FFF8FB", outline="",
                    )

                if (r, c) in win_set:
                    cv.create_oval(
                        px - rad * 1.06, py - rad * 1.06, px + rad * 1.06, py + rad * 1.06,
                        outline=THEME["accent"], width=2.4,
                    )
                elif (r, c) == last_rc:
                    dr = max(2.8, rad * 0.28)
                    cv.create_oval(px - dr, py - dr, px + dr, py + dr, fill=THEME["accent"], outline="#FFFFFF", width=1)

        # 五子连珠高光连线
        if len(self.engine.win_line) >= 5:
            r0, c0 = self.engine.win_line[0]
            r1, c1 = self.engine.win_line[-1]
            cv.create_line(
                m + c0 * cs, m + r0 * cs,
                m + c1 * cs, m + r1 * cs,
                fill=THEME["accent"],
                width=max(2.5, cs * 0.11),
                capstyle=tk.ROUND,
            )

    def _on_close(self):
        self._cancel_ai()
        if self.win and tk.Toplevel.winfo_exists(self.win):
            self.win.destroy()
        self.win = None
