# -*- coding: utf-8 -*-
"""
可扩展「声音按钮板」与轻柔提示音播放模块（纯 Windows 原生 winmm.dll，零第三方依赖）：
- 自动扫描 soundboard/ 下所有非隐藏子文件夹，文件夹叫什么按钮就叫什么，
  点击按钮在该文件夹内随机播放 .mp3/.wav/.wma/.m4a（避免连续两次重复同一条）
- 用户随时在 soundboard/ 下新建文件夹并放入音频，无需改代码或重启，刷新/右键即自动多出一个声音按钮
- 内置专属退出语音目录 soundboard/_exit/（如 撤离撤离.MP3）与默认柔和八音盒提示音（soundboard/_sfx/）
- 支持 0%~100% 音量调节、一键停止播放与静音开关，异步播放不阻塞桌宠动画
"""

import ctypes
import math
import os
import random
import struct
import threading
import tkinter as tk
import wave
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from pet_system import get_work_area

winmm = ctypes.windll.winmm
_mci_send = winmm.mciSendStringW
_mci_send.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p]
_mci_send.restype = ctypes.c_uint

AUDIO_EXTS = {".mp3", ".wav", ".wma", ".m4a"}


def _write_chime_wav(path: Path, notes, sample_rate: int = 22050, gain: float = 0.22):
    """生成轻柔的八音盒风提示音（纯标准库，无外部依赖）"""
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = bytearray()
    for freq, dur in notes:
        n = int(sample_rate * dur)
        for i in range(n):
            t = i / sample_rate
            env = min(1.0, i / (sample_rate * 0.015)) * math.exp(-4.8 * t / max(0.05, dur))
            val = (
                0.75 * math.sin(math.tau * freq * t)
                + 0.25 * math.sin(math.tau * freq * 2.0 * t)
            ) * env * gain
            sample = max(-32767, min(32767, int(val * 32767)))
            frames.extend(struct.pack("<h", sample))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))


def _list_audio_files(folder: Path) -> List[Path]:
    if not folder.exists() or not folder.is_dir():
        return []
    return sorted(
        [f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in AUDIO_EXTS],
        key=lambda p: p.name.lower(),
    )


class AudioManager:
    """管理小只芋可扩展声音按钮、退出语音、轻柔提示音与异步 MCI 播放"""

    def __init__(
        self,
        app_dir: Path,
        volume: int = 70,
        enabled: bool = True,
        bundle_dir: Optional[Path] = None,
    ):
        self.app_dir = app_dir
        self.bundle_dir = bundle_dir or app_dir
        self.soundboard_dir = app_dir / "soundboard"
        self.sfx_dir = self.soundboard_dir / "_sfx"
        self.volume = max(0, min(100, int(volume)))
        self.enabled = bool(enabled)
        self._lock = threading.Lock()
        self._alias_counter = 0
        self._current_alias: Optional[str] = None
        self._last_picked: Dict[str, Path] = {}
        self._ensure_folders()

    def _ensure_folders(self):
        self.soundboard_dir.mkdir(parents=True, exist_ok=True)
        (self.soundboard_dir / "_exit").mkdir(parents=True, exist_ok=True)

        sb_readme = self.soundboard_dir / "使用说明.txt"
        if not sb_readme.exists():
            try:
                sb_readme.write_text(
                    "【小只芋桌宠 · 可扩展声音按钮使用说明】\n\n"
                    "1. 本目录里的每一个普通子文件夹都会自动变成桌宠里的一个「声音按钮」，文件夹叫什么，按钮就叫什么！\n"
                    "2. 点击按钮时，会自动从对应文件夹里随机播放一条 .mp3 / .wav / .m4a 音频。\n"
                    "3. 想增加新按钮？直接在这里「新建文件夹」（例如叫“早安”“撒娇”），把 mp3 放进去，\n"
                    "   然后在声音按钮面板点「🔄 刷新按钮」或重新右键小只芋，新按钮就会自动出现！\n"
                    "4. 特殊约定：\n"
                    "   - 「曼波」文件夹：单击小只芋摸头时会自动随机播放里面的音频。\n"
                    "   - 「_exit」文件夹（以 _ 开头不会显示为按钮）：退出小只芋桌宠时会自动播放里面的音频（如 撤离撤离.MP3）。\n",
                    encoding="utf-8",
                )
            except Exception:
                pass

        # 生成柔和内置提示音（开播 / 提醒 / 轻点击）
        try:
            _write_chime_wav(self.sfx_dir / "live.wav", [(659.25, 0.12), (783.99, 0.12), (1046.50, 0.28)], gain=0.25)
            _write_chime_wav(self.sfx_dir / "reminder.wav", [(523.25, 0.14), (659.25, 0.14), (783.99, 0.24)], gain=0.22)
            _write_chime_wav(self.sfx_dir / "pop.wav", [(880.0, 0.08), (1174.66, 0.11)], gain=0.14)
        except Exception:
            pass

    def _effective_soundboard_dir(self) -> Path:
        if self.soundboard_dir.exists():
            return self.soundboard_dir
        bundled = self.bundle_dir / "soundboard"
        if bundled.exists():
            return bundled
        return self.soundboard_dir

    def set_volume(self, volume: int):
        self.volume = max(0, min(100, int(volume)))

    def set_enabled(self, enabled: bool):
        self.enabled = bool(enabled)
        if not self.enabled:
            self.stop()

    def list_soundboard_buttons(self) -> List[Tuple[str, int]]:
        """
        动态扫描 soundboard/ 下所有非隐藏子文件夹（不以 _ 或 . 开头），
        返回 [(文件夹名, 音频数量), ...]，文件夹叫什么按钮就叫什么。
        """
        sb_dir = self._effective_soundboard_dir()
        if not sb_dir.exists():
            return []
        result: List[Tuple[str, int]] = []
        for entry in sorted(sb_dir.iterdir(), key=lambda p: p.name):
            if not entry.is_dir():
                continue
            if entry.name.startswith("_") or entry.name.startswith("."):
                continue
            cnt = len(_list_audio_files(entry))
            result.append((entry.name, cnt))
        return result

    def count_soundboard_clips(self) -> int:
        total = 0
        for _name, cnt in self.list_soundboard_buttons():
            total += cnt
        total += len(_list_audio_files(self._effective_soundboard_dir() / "_exit"))
        return total

    def _pick_random_no_repeat(self, key: str, files: List[Path]) -> Optional[Path]:
        if not files:
            return None
        if len(files) == 1:
            self._last_picked[key] = files[0]
            return files[0]
        last = self._last_picked.get(key)
        pool = [f for f in files if f != last] or files
        picked = random.choice(pool)
        self._last_picked[key] = picked
        return picked

    def play_event(self, category: str, fallback_sfx: Optional[str] = None) -> bool:
        """播放内置轻柔提示音（如开播提醒、倒计时/喝水提醒）"""
        if not self.enabled or self.volume <= 0 or not fallback_sfx:
            return False
        target = self.sfx_dir / fallback_sfx
        if not target.exists():
            return False
        threading.Thread(target=self._play_file_mci, args=(target, self.volume), daemon=True).start()
        return True

    def play_soundboard(self, folder_name: str, force: bool = True) -> Optional[str]:
        """
        从 soundboard/<folder_name>/ 随机播放一条音频。
        - force=True（用户手动点声音按钮）：只要音量 > 0 即播放
        - force=False（单击摸头自动播放曼波等事件）：遵循 enabled 开关
        返回播放的文件名（不含后缀）；若无音频或静音则返回 None。
        """
        if not force and not self.enabled:
            return None
        vol = self.volume if self.volume > 0 else (70 if force else 0)
        if vol <= 0:
            return None
        folder = self._effective_soundboard_dir() / folder_name
        files = _list_audio_files(folder)
        picked = self._pick_random_no_repeat(f"sb:{folder_name}", files)
        if picked is None:
            return None
        threading.Thread(target=self._play_file_mci, args=(picked, vol), daemon=True).start()
        return picked.stem

    def play_exit_sound(self) -> int:
        """
        退出桌宠时播放退出语音（默认 soundboard/_exit/撤离撤离.MP3）。
        同步打开并开始播放，返回音频总时长（毫秒）以便退出动画等音频播完不被截断。
        """
        if not self.enabled or self.volume <= 0:
            return 0
        sb_dir = self._effective_soundboard_dir()
        files = _list_audio_files(sb_dir / "_exit")
        if not files:
            files = _list_audio_files(sb_dir / "撤离撤离")
        picked = self._pick_random_no_repeat("sb:_exit", files)
        if picked is None:
            return 0
        return self._play_file_mci(picked, self.volume, return_length=True)

    def _play_file_mci(self, file_path: Path, vol_percent: int, return_length: bool = False) -> int:
        with self._lock:
            if self._current_alias:
                try:
                    _mci_send(f"close {self._current_alias}", None, 0, None)
                except Exception:
                    pass
                self._current_alias = None

            self._alias_counter += 1
            alias = f"xzy_audio_{self._alias_counter}"
            self._current_alias = alias

            fpath = str(file_path.resolve())
            err = _mci_send(f'open "{fpath}" type mpegvideo alias {alias}', None, 0, None)
            if err != 0:
                err = _mci_send(f'open "{fpath}" alias {alias}', None, 0, None)
            if err != 0:
                self._current_alias = None
                return 0

            dur_ms = 0
            if return_length:
                try:
                    _mci_send(f"set {alias} time format milliseconds", None, 0, None)
                    buf = ctypes.create_unicode_buffer(128)
                    if _mci_send(f"status {alias} length", buf, 127, None) == 0 and buf.value.isdigit():
                        dur_ms = int(buf.value)
                except Exception:
                    dur_ms = 0

            mci_vol = int(max(0, min(100, vol_percent)) * 10)  # MCI volume range: 0..1000
            _mci_send(f"setaudio {alias} volume to {mci_vol}", None, 0, None)
            _mci_send(f"play {alias}", None, 0, None)
            return dur_ms

    def stop(self):
        with self._lock:
            if self._current_alias:
                try:
                    _mci_send(f"close {self._current_alias}", None, 0, None)
                except Exception:
                    pass
                self._current_alias = None


class SoundboardWindow:
    """小只芋可扩展声音按钮面板（文件夹名即按钮名，支持随时新建文件夹自动扩展）"""

    def __init__(self, pet):
        self.pet = pet
        self.win: Optional[tk.Toplevel] = None
        self.grid_frame: Optional[tk.Frame] = None
        self.lbl_playing: Optional[tk.Label] = None
        self._dpi: float = 1.0

    def show(self):
        if self.win and tk.Toplevel.winfo_exists(self.win):
            self.refresh()
            self.win.deiconify()
            self.win.lift()
            return

        win = tk.Toplevel(self.pet.root)
        self.win = win
        win.title("🎵 小只芋声音按钮板")
        win.configure(bg="#FFF6FA")
        win.resizable(True, True)
        win.attributes("-topmost", True)

        dpi = max(1.0, win.winfo_fpixels("1i") / 96.0)
        self._dpi = dpi
        pad = int(14 * dpi)

        # 顶部粉嫩说明卡片
        top = tk.Frame(win, bg="#FFE6F0", padx=pad, pady=int(10 * dpi))
        top.pack(fill=tk.X, padx=pad, pady=(pad, int(8 * dpi)))
        tk.Label(
            top,
            text="🎵 小只芋声音按钮板（可扩展）",
            font=("Microsoft YaHei UI", 11, "bold"),
            fg="#4A2535",
            bg="#FFE6F0",
            anchor="w",
        ).pack(fill=tk.X)
        tk.Label(
            top,
            text="点击按钮随机播放文件夹内音频 · 在声音文件夹中新建子文件夹即可自动多出一个同名按钮！",
            font=("Microsoft YaHei UI", 8),
            fg="#7A495D",
            bg="#FFE6F0",
            anchor="w",
            justify=tk.LEFT,
            wraplength=int(420 * dpi),
        ).pack(fill=tk.X, pady=(3, 0))

        # 动态按钮网格卡片
        card = tk.Frame(win, bg="#FFFFFF", bd=1, relief="solid", padx=pad, pady=int(12 * dpi))
        card.pack(fill=tk.BOTH, expand=True, padx=pad, pady=(0, int(8 * dpi)))

        self.grid_frame = tk.Frame(card, bg="#FFFFFF")
        self.grid_frame.pack(fill=tk.BOTH, expand=True)

        self.lbl_playing = tk.Label(
            card,
            text="准备就绪：点击上方任意按钮随机播放~",
            font=("Microsoft YaHei UI", 8),
            fg="#8A5A6D",
            bg="#FFFFFF",
            anchor="w",
        )
        self.lbl_playing.pack(fill=tk.X, pady=(int(10 * dpi), 0))

        # 底部操作栏
        bar = tk.Frame(win, bg="#FFF6FA")
        bar.pack(fill=tk.X, padx=pad, pady=(0, pad))

        tk.Button(
            bar,
            text="⏹ 停止播放",
            command=self._on_stop,
            font=("Microsoft YaHei UI", 9, "bold"),
            bg="#FFE4EE",
            fg="#B83B68",
            activebackground="#F9BBD1",
            bd=0,
            padx=int(10 * dpi),
            pady=int(6 * dpi),
            cursor="hand2",
        ).pack(side=tk.LEFT)

        tk.Button(
            bar,
            text="🔄 刷新按钮",
            command=self.refresh,
            font=("Microsoft YaHei UI", 9),
            bg="#FFDBE8",
            fg="#4A2535",
            activebackground="#F9BBD1",
            bd=0,
            padx=int(10 * dpi),
            pady=int(6 * dpi),
            cursor="hand2",
        ).pack(side=tk.LEFT, padx=(int(8 * dpi), 0))

        tk.Button(
            bar,
            text="📂 打开声音文件夹 (+新建按钮)",
            command=self._open_folder,
            font=("Microsoft YaHei UI", 9, "bold"),
            bg="#F26D94",
            fg="#FFFFFF",
            activebackground="#D95380",
            activeforeground="#FFFFFF",
            bd=0,
            padx=int(12 * dpi),
            pady=int(6 * dpi),
            cursor="hand2",
        ).pack(side=tk.RIGHT)

        self.refresh()
        win.update_idletasks()
        wl, wt, wr, wb = get_work_area()
        fit_w = min(wr - wl - 48, max(int(440 * dpi), win.winfo_reqwidth() + int(24 * dpi)))
        fit_h = min(wb - wt - 48, max(int(280 * dpi), win.winfo_reqheight() + int(16 * dpi)))
        win.minsize(int(380 * dpi), int(240 * dpi))
        cx = wl + (wr - wl - fit_w) // 2
        cy = wt + (wb - wt - fit_h) // 2
        win.geometry(f"{fit_w}x{fit_h}+{cx}+{cy}")

    def _open_folder(self):
        d = self.pet.audio.soundboard_dir
        d.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(str(d))
        except Exception:
            pass

    def _on_stop(self):
        self.pet.audio.stop()
        if self.lbl_playing and tk.Label.winfo_exists(self.lbl_playing):
            self.lbl_playing.config(text="⏹ 已停止播放", fg="#8A5A6D")

    def _on_click_button(self, folder_name: str):
        stem = self.pet.play_soundboard_button(folder_name)
        if self.lbl_playing and tk.Label.winfo_exists(self.lbl_playing):
            if stem:
                self.lbl_playing.config(text=f"🔊 正在随机播放【{folder_name}】：{stem}", fg="#D95380")
            else:
                self.lbl_playing.config(
                    text=f"⚠️ 文件夹「{folder_name}」里还没有音频文件，放进 .mp3/.wav 就能播放啦~",
                    fg="#B86B00",
                )

    def refresh(self):
        if not (self.grid_frame and tk.Frame.winfo_exists(self.grid_frame)):
            return
        for w in self.grid_frame.winfo_children():
            w.destroy()

        dpi = self._dpi
        buttons = self.pet.audio.list_soundboard_buttons()
        if not buttons:
            tk.Label(
                self.grid_frame,
                text="声音文件夹里还没有子文件夹哦！点击右下角打开文件夹，新建文件夹并放入 mp3 即可。",
                font=("Microsoft YaHei UI", 9),
                fg="#8A5A6D",
                bg="#FFFFFF",
                wraplength=int(380 * dpi),
            ).pack(pady=int(18 * dpi))
            return

        cols = 2 if len(buttons) <= 6 else 3
        for c in range(cols):
            self.grid_frame.columnconfigure(c, weight=1)

        for idx, (name, cnt) in enumerate(buttons):
            r, c = divmod(idx, cols)
            label_txt = f"🔊 {name} ({cnt})" if cnt > 0 else f"📁 {name} (空)"
            tk.Button(
                self.grid_frame,
                text=label_txt,
                command=lambda fn=name: self._on_click_button(fn),
                font=("Microsoft YaHei UI", 10, "bold"),
                bg="#FFDBE8" if cnt > 0 else "#F5EDF0",
                fg="#4A2535" if cnt > 0 else "#9A6B7E",
                activebackground="#F9BBD1",
                activeforeground="#4A2535",
                bd=0,
                padx=int(12 * dpi),
                pady=int(10 * dpi),
                cursor="hand2",
            ).grid(row=r, column=c, sticky="ew", padx=5, pady=5)
