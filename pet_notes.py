# -*- coding: utf-8 -*-
"""
小只芋桌面实用伴侣模块：
1. StickyNotesWindow : 小只芋主题桌面便签本（待办勾选清单 + 自由随手记，自动保存至 pet_notes.json）
2. ReminderCenterWindow : 统一「提醒与专注中心」（合并 25 分钟番茄钟 + 自定义倒计时 + 定时喝水/久坐循环提醒）
全部原生适配 Windows 高 DPI 缩放并支持自由调整窗口大小。
"""

import json
import tkinter as tk
from pathlib import Path
from typing import List, Optional

from pet_system import get_work_area
from pet_ui import THEME, CardFrame, PillButton, StyledEntry, apply_window_theme, get_dpi, make_header_card


class StickyNotesWindow:
    """小只芋主题轻量桌面便签与待办清单"""

    def __init__(self, pet):
        self.pet = pet
        self.notes_path: Path = getattr(pet, "data_dir", pet.app_dir) / "pet_notes.json"
        self.win: Optional[tk.Toplevel] = None
        self.data = self._load_notes()

        self.entry_todo: Optional[tk.Entry] = None
        self.todo_frame: Optional[tk.Frame] = None
        self.txt_memo: Optional[tk.Text] = None
        self._save_timer: Optional[str] = None

    def _load_notes(self) -> dict:
        defaults = {
            "todos": [
                {"text": "记得每天多喝温水，少熬夜！", "done": False},
                {"text": "看看小只芋今天 10 点早播有没有迟到", "done": False},
            ],
            "memo": "",
        }
        if self.notes_path.exists():
            try:
                loaded = json.loads(self.notes_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    defaults.update(loaded)
            except Exception:
                pass
        return defaults

    def _save_notes(self):
        if self.txt_memo and tk.Text.winfo_exists(self.txt_memo):
            self.data["memo"] = self.txt_memo.get("1.0", "end-1c")
        try:
            self.notes_path.write_text(
                json.dumps(self.data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def _schedule_memo_save(self, _event=None):
        if self.win and self._save_timer:
            try:
                self.win.after_cancel(self._save_timer)
            except Exception:
                pass
        if self.win and tk.Toplevel.winfo_exists(self.win):
            self._save_timer = self.win.after(400, self._save_notes)

    def show(self):
        if self.win and tk.Toplevel.winfo_exists(self.win):
            self.win.deiconify()
            self.win.lift()
            return

        win = tk.Toplevel(self.pet.root)
        self.win = win
        win.title("📝 小只芋的桌面便签本")
        apply_window_theme(win, icon_path=self.pet.app_dir / "assets" / "app_icon.ico", topmost=True)
        win.resizable(True, True)
        win.protocol("WM_DELETE_WINDOW", self._on_close)

        dpi = get_dpi(win)
        pad = int(15 * dpi)

        # 标题栏
        top = make_header_card(
            win,
            title="📝 小只芋的随手便签 & 待办清单",
            subtitle="随时记录待办与灵感，自动本地保存 · 也可在 AI 气泡里直接说帮我加待办",
            dpi=dpi,
        )
        top.pack(fill=tk.X, padx=pad, pady=(pad, int(10 * dpi)))

        # 待办输入行
        add_bar = tk.Frame(win, bg=THEME["bg"])
        add_bar.pack(fill=tk.X, padx=pad, pady=(0, int(10 * dpi)))
        self.entry_todo = StyledEntry(add_bar, font=(THEME["font"], 9), padx=int(9 * dpi), pady=int(5 * dpi))
        self.entry_todo.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, int(8 * dpi)))
        self.entry_todo.bind("<Return>", lambda _e: self._add_todo())

        PillButton(
            add_bar,
            text="＋ 添加待办",
            command=self._add_todo,
            variant="primary",
            font_size=9,
            bold=True,
            padx=int(12 * dpi),
            pady=int(6 * dpi),
            parent_bg=THEME["bg"],
        ).pack(side=tk.RIGHT)

        # 待办列表区
        todo_card = CardFrame(win, padx=int(13 * dpi), pady=int(11 * dpi))
        todo_card.pack(fill=tk.X, padx=pad, pady=(0, int(10 * dpi)))

        todo_head = tk.Frame(todo_card.body, bg=THEME["card"])
        todo_head.pack(fill=tk.X, pady=(0, int(6 * dpi)))
        tk.Label(
            todo_head,
            text="✅ 今日待办",
            font=(THEME["font"], 9, "bold"),
            fg=THEME["ink_accent"],
            bg=THEME["card"],
        ).pack(side=tk.LEFT)
        PillButton(
            todo_head,
            text="清理已完成",
            command=self._clear_done,
            variant="ghost",
            font_size=8,
            bold=False,
            padx=int(9 * dpi),
            pady=int(3 * dpi),
            radius=8,
            parent_bg=THEME["card"],
        ).pack(side=tk.RIGHT)

        self.todo_frame = tk.Frame(todo_card.body, bg=THEME["card"])
        self.todo_frame.pack(fill=tk.X)
        self._render_todos()

        # 自由随手记区
        memo_card = CardFrame(win, padx=int(13 * dpi), pady=int(11 * dpi))
        memo_card.pack(fill=tk.BOTH, expand=True, padx=pad, pady=(0, pad))
        tk.Label(
            memo_card.body,
            text="✏️ 随手记（实时自动保存）",
            font=(THEME["font"], 9, "bold"),
            fg=THEME["ink_accent"],
            bg=THEME["card"],
            anchor="w",
        ).pack(fill=tk.X, pady=(0, int(6 * dpi)))

        memo_box = tk.Frame(
            memo_card.body,
            bg=THEME["inset_border"],
            padx=1,
            pady=1,
        )
        memo_box.pack(fill=tk.BOTH, expand=True)
        self.txt_memo = tk.Text(
            memo_box,
            font=(THEME["font"], 9),
            bg=THEME["inset"],
            fg=THEME["ink"],
            insertbackground=THEME["accent"],
            selectbackground=THEME["select_bg"],
            selectforeground=THEME["ink"],
            relief="flat",
            bd=0,
            padx=int(8 * dpi),
            pady=int(6 * dpi),
            wrap=tk.WORD,
            height=6,
        )
        self.txt_memo.pack(fill=tk.BOTH, expand=True)
        self.txt_memo.insert("1.0", self.data.get("memo", ""))
        self.txt_memo.bind("<KeyRelease>", self._schedule_memo_save)

        win.update_idletasks()
        wl, wt, wr, wb = get_work_area()
        fit_w = min(wr - wl - 48, max(int(420 * dpi), win.winfo_reqwidth() + int(20 * dpi)))
        fit_h = min(wb - wt - 48, max(int(450 * dpi), win.winfo_reqheight() + int(20 * dpi)))
        win.minsize(int(350 * dpi), int(360 * dpi))
        cx = wl + (wr - wl - fit_w) // 2
        cy = wt + (wb - wt - fit_h) // 2
        win.geometry(f"{fit_w}x{fit_h}+{cx}+{cy}")

    def _render_todos(self):
        if not (self.todo_frame and tk.Frame.winfo_exists(self.todo_frame)):
            return
        for child in self.todo_frame.winfo_children():
            child.destroy()

        todos: List[dict] = self.data.get("todos", [])
        if not todos:
            tk.Label(
                self.todo_frame,
                text="暂无待办，芋友可以安心摸鱼喝奶茶啦~",
                font=("Microsoft YaHei UI", 8),
                fg="#9E7486",
                bg="#FFFFFF",
                anchor="w",
            ).pack(fill=tk.X, pady=2)
            return

        for idx, item in enumerate(todos):
            row = tk.Frame(
                self.todo_frame,
                bg=THEME["inset"],
                highlightthickness=1,
                highlightbackground=THEME["inset_border"],
                padx=6,
                pady=3,
            )
            row.pack(fill=tk.X, pady=2)
            var = tk.BooleanVar(value=bool(item.get("done", False)))
            font_style = (THEME["font"], 9, "overstrike") if var.get() else (THEME["font"], 9)
            fg_col = "#A88A97" if var.get() else THEME["ink"]

            cb = tk.Checkbutton(
                row,
                text=item.get("text", ""),
                variable=var,
                command=lambda i=idx, v=var: self._toggle_todo(i, v.get()),
                font=font_style,
                fg=fg_col,
                bg=THEME["inset"],
                activebackground=THEME["inset"],
                selectcolor="#FFE4EF",
                anchor="w",
                cursor="hand2",
            )
            cb.pack(side=tk.LEFT, fill=tk.X, expand=True)

            tk.Button(
                row,
                text="✕",
                command=lambda i=idx: self._delete_todo(i),
                font=(THEME["font"], 8),
                bg=THEME["inset"],
                fg="#C2869E",
                activebackground="#FFE2EC",
                activeforeground=THEME["danger_fg"],
                bd=0,
                padx=5,
                cursor="hand2",
            ).pack(side=tk.RIGHT)

    def add_todo_item(self, text: str):
        """供 AI 自然语言指令直接向桌面便签添加待办（无论便签窗是否打开均可保存）"""
        clean = text.strip()
        if not clean:
            return
        self.data.setdefault("todos", []).append({"text": clean, "done": False})
        self._render_todos()
        self._save_notes()

    def _add_todo(self):
        if not self.entry_todo:
            return
        text = self.entry_todo.get().strip()
        if not text:
            return
        self.entry_todo.delete(0, tk.END)
        self.add_todo_item(text)

    def _toggle_todo(self, idx: int, done: bool):
        todos = self.data.get("todos", [])
        if 0 <= idx < len(todos):
            todos[idx]["done"] = done
            self._render_todos()
            self._save_notes()
            if done:
                self.pet.say(f"叮咚~完成一项待办「{todos[idx]['text']}」，芋友真棒！", duration_ms=3400)

    def _delete_todo(self, idx: int):
        todos = self.data.get("todos", [])
        if 0 <= idx < len(todos):
            todos.pop(idx)
            self._render_todos()
            self._save_notes()

    def _clear_done(self):
        self.data["todos"] = [t for t in self.data.get("todos", []) if not t.get("done")]
        self._render_todos()
        self._save_notes()

    def _on_close(self):
        self._save_notes()
        if self.win:
            self.win.destroy()
            self.win = None


class ReminderCenterWindow:
    """统一「提醒与专注中心」（番茄钟 + 自定义倒计时 + 定时喝水/久坐提醒）"""

    def __init__(self, pet):
        self.pet = pet
        self.win: Optional[tk.Toplevel] = None
        self.lbl_timer_status: Optional[tk.Label] = None
        self.entry_mins: Optional[tk.Entry] = None
        self.entry_label: Optional[tk.Entry] = None
        self.entry_sched_time: Optional[tk.Entry] = None
        self.entry_sched_label: Optional[tk.Entry] = None
        self.sched_frame: Optional[tk.Frame] = None
        self.hydration_var: Optional[tk.IntVar] = None

    def show(self):
        if self.win and tk.Toplevel.winfo_exists(self.win):
            self.refresh()
            self.win.deiconify()
            self.win.lift()
            return

        win = tk.Toplevel(self.pet.root)
        self.win = win
        win.title("⏰ 小只芋 · 提醒与专注中心")
        apply_window_theme(win, icon_path=self.pet.app_dir / "assets" / "app_icon.ico", topmost=True)
        win.resizable(True, True)

        dpi = get_dpi(win)
        pad = int(15 * dpi)

        # 顶部说明
        top = make_header_card(
            win,
            title="⏰ 提醒与专注中心",
            subtitle="由小只芋亲自监督 · 番茄钟期间自动切换安静伴读模式不乱跑",
            dpi=dpi,
        )
        top.pack(fill=tk.X, padx=pad, pady=(pad, int(10 * dpi)))

        # 1. 番茄钟 & 自定义倒计时卡片
        card1 = CardFrame(win, padx=int(14 * dpi), pady=int(12 * dpi))
        card1.pack(fill=tk.X, padx=pad, pady=(0, int(10 * dpi)))

        tk.Label(
            card1.body,
            text="🍅 专注番茄钟 & ⏳ 自定义倒计时",
            font=(THEME["font"], 10, "bold"),
            fg=THEME["ink_accent"],
            bg=THEME["card"],
            anchor="w",
        ).pack(fill=tk.X)

        self.lbl_timer_status = tk.Label(
            card1.body,
            text="",
            font=(THEME["font"], 9, "bold"),
            fg=THEME["ink"],
            bg=THEME["card"],
            anchor="w",
        )
        self.lbl_timer_status.pack(fill=tk.X, pady=(int(4 * dpi), int(8 * dpi)))

        PillButton(
            card1.body,
            text="🍅 开启 / 停止 25 分钟番茄钟  (+10 好感)",
            command=lambda: (self.pet.toggle_pomodoro(), self.refresh()),
            variant="primary",
            font_size=9,
            bold=True,
            padx=int(12 * dpi),
            pady=int(7 * dpi),
            parent_bg=THEME["card"],
        ).pack(fill=tk.X, pady=(0, int(10 * dpi)))

        custom_row = tk.Frame(card1.body, bg=THEME["card"])
        custom_row.pack(fill=tk.X)
        tk.Label(custom_row, text="自定义", font=(THEME["font"], 9), fg=THEME["ink_body"], bg=THEME["card"]).pack(side=tk.LEFT)
        self.entry_mins = StyledEntry(custom_row, width=5, font=(THEME["font"], 9), padx=6, pady=4)
        self.entry_mins.insert(0, "10")
        self.entry_mins.pack(side=tk.LEFT, padx=5)
        tk.Label(custom_row, text="分钟 · 事项", font=(THEME["font"], 9), fg=THEME["ink_body"], bg=THEME["card"]).pack(side=tk.LEFT)
        self.entry_label = StyledEntry(custom_row, font=(THEME["font"], 9), padx=7, pady=4)
        self.entry_label.insert(0, "休息一下")
        self.entry_label.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        PillButton(
            custom_row,
            text="开始",
            command=self._start_custom,
            variant="soft",
            font_size=9,
            bold=True,
            padx=int(12 * dpi),
            pady=int(5 * dpi),
            parent_bg=THEME["card"],
        ).pack(side=tk.RIGHT)

        # 2. 定时提醒清单卡片
        card_sched = CardFrame(win, padx=int(14 * dpi), pady=int(12 * dpi))
        card_sched.pack(fill=tk.X, padx=pad, pady=(0, int(10 * dpi)))

        tk.Label(
            card_sched.body,
            text="🔔 指定时间提醒",
            font=(THEME["font"], 10, "bold"),
            fg=THEME["ink_accent"],
            bg=THEME["card"],
            anchor="w",
        ).pack(fill=tk.X)
        tk.Label(
            card_sched.body,
            text="也可直接在 AI 聊天气泡里说“15:30 提醒我开会”自动写入",
            font=(THEME["font"], 8),
            fg=THEME["ink_muted"],
            bg=THEME["card"],
            anchor="w",
        ).pack(fill=tk.X, pady=(2, int(8 * dpi)))

        sched_row = tk.Frame(card_sched.body, bg=THEME["card"])
        sched_row.pack(fill=tk.X, pady=(0, int(8 * dpi)))
        tk.Label(sched_row, text="时间", font=(THEME["font"], 9), fg=THEME["ink_body"], bg=THEME["card"]).pack(side=tk.LEFT)
        self.entry_sched_time = StyledEntry(sched_row, width=9, font=(THEME["font"], 9), padx=6, pady=4)
        self.entry_sched_time.insert(0, "18:00")
        self.entry_sched_time.pack(side=tk.LEFT, padx=5)
        tk.Label(sched_row, text="内容", font=(THEME["font"], 9), fg=THEME["ink_body"], bg=THEME["card"]).pack(side=tk.LEFT)
        self.entry_sched_label = StyledEntry(sched_row, font=(THEME["font"], 9), padx=7, pady=4)
        self.entry_sched_label.insert(0, "准时下班")
        self.entry_sched_label.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        self.entry_sched_label.bind("<Return>", lambda _e: self._add_scheduled())
        PillButton(
            sched_row,
            text="＋ 添加",
            command=self._add_scheduled,
            variant="soft",
            font_size=9,
            bold=True,
            padx=int(11 * dpi),
            pady=int(5 * dpi),
            parent_bg=THEME["card"],
        ).pack(side=tk.RIGHT)

        self.sched_frame = tk.Frame(card_sched.body, bg=THEME["card"])
        self.sched_frame.pack(fill=tk.X)

        # 3. 定时喝水 / 久坐提醒卡片
        card2 = CardFrame(win, padx=int(14 * dpi), pady=int(12 * dpi))
        card2.pack(fill=tk.X, padx=pad, pady=(0, int(8 * dpi)))

        tk.Label(
            card2.body,
            text="💧 定时喝水 & 久坐起身循环提醒",
            font=(THEME["font"], 10, "bold"),
            fg=THEME["ink_accent"],
            bg=THEME["card"],
            anchor="w",
        ).pack(fill=tk.X, pady=(0, int(6 * dpi)))

        self.hydration_var = tk.IntVar(value=int(self.pet.save_data.get("hydration_minutes", 45)))
        opt_row = tk.Frame(card2.body, bg=THEME["card"])
        opt_row.pack(fill=tk.X)
        for mins, text in [(0, "关闭"), (30, "每 30 分钟"), (45, "每 45 分钟 (推荐)"), (60, "每 60 分钟")]:
            tk.Radiobutton(
                opt_row,
                text=text,
                variable=self.hydration_var,
                value=mins,
                command=lambda m=mins: self.pet.set_hydration_interval(m),
                font=(THEME["font"], 9),
                fg=THEME["ink"],
                bg=THEME["card"],
                activebackground=THEME["card"],
                selectcolor="#FFE4EF",
                cursor="hand2",
            ).pack(side=tk.LEFT, padx=(0, int(10 * dpi)))

        tk.Label(
            win,
            text="提示：所有提醒到点后，小只芋会弹出对话气泡并播放轻柔提示音",
            font=(THEME["font"], 8),
            fg=THEME["ink_muted"],
            bg=THEME["bg"],
        ).pack(side=tk.BOTTOM, pady=(int(2 * dpi), int(12 * dpi)), padx=pad)

        self.refresh()
        win.update_idletasks()
        wl, wt, wr, wb = get_work_area()
        fit_w = min(wr - wl - 48, max(int(480 * dpi), win.winfo_reqwidth() + int(24 * dpi)))
        fit_h = min(wb - wt - 48, win.winfo_reqheight() + int(16 * dpi))
        win.minsize(min(fit_w, int(440 * dpi)), min(fit_h, int(340 * dpi)))
        cx = wl + (wr - wl - fit_w) // 2
        cy = wt + (wb - wt - fit_h) // 2
        win.geometry(f"{fit_w}x{fit_h}+{cx}+{cy}")

    def _start_custom(self):
        if not self.entry_mins or not self.entry_label:
            return
        try:
            mins = int(self.entry_mins.get().strip())
        except ValueError:
            mins = 0
        if mins <= 0 or mins > 360:
            self.pet.say("请输入 1~360 之间的分钟数哦芋友~", duration_ms=3200)
            return
        label = self.entry_label.get().strip() or "倒计时"
        self.pet.start_custom_timer(mins, label)
        self.refresh()

    def _add_scheduled(self):
        if not self.entry_sched_time or not self.entry_sched_label:
            return
        t_str = self.entry_sched_time.get().strip()
        label = self.entry_sched_label.get().strip()
        if not t_str or not label:
            self.pet.say("请填写提醒时间（如 15:30）和提醒内容哦~", duration_ms=3200)
            return
        added = self.pet.add_scheduled_reminder(t_str, label)
        if added:
            self.entry_sched_label.delete(0, tk.END)
            self.pet.say(f"🔔 已添加定时提醒 {added}「{label}」，到点我会准时叫你！", duration_ms=3800)
            self.refresh()
        else:
            self.pet.say("时间格式请写成 HH:MM（如 15:30）或 YYYY-MM-DD HH:MM 哦~", duration_ms=3600)

    def _render_scheduled(self):
        if not (self.sched_frame and tk.Frame.winfo_exists(self.sched_frame)):
            return
        for w in self.sched_frame.winfo_children():
            w.destroy()
        items = [r for r in self.pet.save_data.get("scheduled_reminders", []) if not r.get("done")]
        if not items:
            tk.Label(
                self.sched_frame,
                text="暂无待触发的定时提醒",
                font=("Microsoft YaHei UI", 8),
                fg="#9E6E80",
                bg="#FFFFFF",
                anchor="w",
            ).pack(fill=tk.X, pady=2)
            return
        for item in items[:8]:
            row = tk.Frame(
                self.sched_frame,
                bg=THEME["inset"],
                highlightthickness=1,
                highlightbackground=THEME["inset_border"],
                padx=8,
                pady=4,
            )
            row.pack(fill=tk.X, pady=2)
            tk.Label(
                row,
                text=f"⏰ {item.get('time', '')}   {item.get('label', '')}",
                font=(THEME["font"], 9),
                fg=THEME["ink"],
                bg=THEME["inset"],
                anchor="w",
            ).pack(side=tk.LEFT, fill=tk.X, expand=True)
            rid = item.get("id", "")
            tk.Button(
                row,
                text="✕",
                command=lambda r_id=rid: (self.pet.remove_scheduled_reminder(r_id), self.refresh()),
                font=(THEME["font"], 8),
                bg=THEME["inset"],
                fg="#C2869E",
                activebackground="#FFE2EC",
                activeforeground=THEME["danger_fg"],
                bd=0,
                padx=4,
                cursor="hand2",
            ).pack(side=tk.RIGHT)

    def refresh(self):
        if not (self.win and tk.Toplevel.winfo_exists(self.win)):
            return
        if self.pet.pomodoro_remaining > 0:
            mm, ss = divmod(self.pet.pomodoro_remaining, 60)
            if self.pet.active_timer_kind == "pomodoro":
                self.lbl_timer_status.config(text=f"🍅 番茄钟监督中：{mm:02d}:{ss:02d}")
            else:
                self.lbl_timer_status.config(text=f"⏳ {self.pet.active_timer_label}：{mm:02d}:{ss:02d}")
        else:
            self.lbl_timer_status.config(text="当前没有进行中的倒计时")
        self._render_scheduled()
        if self.hydration_var is not None:
            self.hydration_var.set(int(self.pet.save_data.get("hydration_minutes", 45)))
