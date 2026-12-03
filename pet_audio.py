# -*- coding: utf-8 -*-
"""
本地语音包 & 轻柔提示音播放模块（纯 Windows 原生 winmm.dll，零第三方依赖）：
- 自动创建 voices/ 分类文件夹与使用说明，支持用户自由拖入小只芋 B 站切片音频 (.mp3 / .wav)
- 自动生成温和不刺耳的默认提示音效（用于开播提醒、喝水/专注提醒）
- 支持 0%~100% 音量调节与静音开关，异步播放绝不卡顿桌宠动画
"""

import ctypes
import math
import random
import struct
import threading
import wave
from pathlib import Path
from typing import Optional

winmm = ctypes.windll.winmm
_mci_send = winmm.mciSendStringW
_mci_send.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p]
_mci_send.restype = ctypes.c_uint

AUDIO_EXTS = {".mp3", ".wav", ".wma", ".m4a"}

VOICE_CATEGORIES = {
    "startup": "启动问候语音",
    "live": "B站开播提醒语音",
    "headpat": "摸摸头语音",
    "poke": "戳一戳/分部位触摸语音",
    "milktea": "投喂奶茶/蛋糕语音",
    "gunner": "切换冷酷枪女语音",
    "hooded": "切换白蓝猫耳兜帽语音",
    "reminder": "喝水/久坐/专注完成提醒语音",
}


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
            # 柔和包络：快速淡入 + 指数自然衰减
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


class AudioManager:
    """管理小只芋语音包目录、默认提示音与异步音频播放"""

    def __init__(self, app_dir: Path, volume: int = 70, enabled: bool = True):
        self.voices_dir = app_dir / "voices"
        self.sfx_dir = self.voices_dir / "_sfx"
        self.volume = max(0, min(100, int(volume)))
        self.enabled = bool(enabled)
        self._lock = threading.Lock()
        self._alias_counter = 0
        self._current_alias: Optional[str] = None
        self._ensure_folders()

    def _ensure_folders(self):
        self.voices_dir.mkdir(parents=True, exist_ok=True)
        for cat in VOICE_CATEGORIES:
            (self.voices_dir / cat).mkdir(parents=True, exist_ok=True)

        readme = self.voices_dir / "使用说明.txt"
        if not readme.exists():
            lines = [
                "【小只芋桌宠 · 本地语音包使用说明】",
                "",
                "只要把你喜欢的小只芋直播切片语音（支持 .mp3 / .wav 格式）放进对应的子文件夹里，",
                "触发相应事件时桌宠就会自动随机播放语音！无需改任何代码，也不用重启：",
                "",
            ]
            for cat, desc in VOICE_CATEGORIES.items():
                lines.append(f"  - voices/{cat}/  ->  {desc}")
            lines.extend([
                "",
                "提示：如果文件夹是空的，开播提醒与喝水/专注提醒会自动播放内置的轻柔八音盒提示音；",
                "在桌宠右键菜单「⚙️ 偏好设置 -> 🔊 声音与音量」中可以随时调节音量或静音。",
            ])
            try:
                readme.write_text("\n".join(lines), encoding="utf-8")
            except Exception:
                pass

        # 生成柔和内置提示音（开播 / 提醒 / 轻点击）
        try:
            _write_chime_wav(self.sfx_dir / "live.wav", [(659.25, 0.12), (783.99, 0.12), (1046.50, 0.28)], gain=0.25)
            _write_chime_wav(self.sfx_dir / "reminder.wav", [(523.25, 0.14), (659.25, 0.14), (783.99, 0.24)], gain=0.22)
            _write_chime_wav(self.sfx_dir / "pop.wav", [(880.0, 0.08), (1174.66, 0.11)], gain=0.14)
        except Exception:
            pass

    def set_volume(self, volume: int):
        self.volume = max(0, min(100, int(volume)))

    def set_enabled(self, enabled: bool):
        self.enabled = bool(enabled)
        if not self.enabled:
            self.stop()

    def count_custom_voices(self) -> int:
        total = 0
        for cat in VOICE_CATEGORIES:
            folder = self.voices_dir / cat
            if folder.exists():
                total += sum(1 for f in folder.iterdir() if f.is_file() and f.suffix.lower() in AUDIO_EXTS)
        return total

    def _pick_file(self, category: str, fallback_sfx: Optional[str] = None) -> Optional[Path]:
        folder = self.voices_dir / category
        if folder.exists():
            files = [f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in AUDIO_EXTS]
            if files:
                return random.choice(files)
        if fallback_sfx:
            p = self.sfx_dir / fallback_sfx
            if p.exists():
                return p
        return None

    def play_event(self, category: str, fallback_sfx: Optional[str] = None):
        if not self.enabled or self.volume <= 0:
            return
        target = self._pick_file(category, fallback_sfx=fallback_sfx)
        if target is None:
            return
        threading.Thread(target=self._play_file_mci, args=(target, self.volume), daemon=True).start()

    def _play_file_mci(self, file_path: Path, vol_percent: int):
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
                return

            mci_vol = int(vol_percent * 10)  # MCI volume range: 0..1000
            _mci_send(f"setaudio {alias} volume to {mci_vol}", None, 0, None)
            _mci_send(f"play {alias}", None, 0, None)

    def stop(self):
        with self._lock:
            if self._current_alias:
                try:
                    _mci_send(f"close {self._current_alias}", None, 0, None)
                except Exception:
                    pass
                self._current_alias = None
