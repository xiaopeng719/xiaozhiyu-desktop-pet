# -*- coding: utf-8 -*-
"""
为「小只芋桌宠 v1.1.0」128 秒（2分08秒）功能介绍宣传 PV 合成：
1. 原创 128 BPM 立体声日系软萌樱花流行 BGM（全长 128.0s，段落起伏自然不单调）
2. 分镜转场轻柔音效
3. 精准混入小只芋真实原声切片（含 BGM 自动闪避 Ducking）：
   - 39.5s 单击摸头演示 -> 曼波1.MP3
   - 74.5s 声音按钮演示 -> 笑1.mp3
   - 118.2s 飞碟撤离尾声 -> 撤离撤离.MP3
输出：promo_video/promo_bgm_v2.wav (44100 Hz, 16-bit Stereo, 128.0s)
"""

import math
import subprocess
import wave
from pathlib import Path
from typing import Tuple
import numpy as np

APP_DIR = Path(r"d:\antigravity\新建文件夹\xiaozhiyu_pet")
PROMO_DIR = APP_DIR / "promo_video"
SOUNDBOARD_DIR = APP_DIR / "soundboard"
OUT_WAV = PROMO_DIR / "promo_bgm_v2.wav"

SR = 44100
DURATION = 128.0
N_SAMPLES = int(SR * DURATION)
BPM = 124.0
BEAT = 60.0 / BPM
STEP = BEAT / 2.0


def midi_to_hz(midi: int) -> float:
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


def add_stereo(buf_l: np.ndarray, buf_r: np.ndarray, start_s: float, sig: np.ndarray, pan: float = 0.0, gain: float = 1.0):
    i0 = int(round(start_s * SR))
    if i0 >= N_SAMPLES:
        return
    i1 = min(N_SAMPLES, i0 + len(sig))
    if i1 <= 0:
        return
    src0 = max(0, -i0)
    dst0 = max(0, i0)
    seg = sig[src0 : src0 + (i1 - dst0)] * gain
    gl = math.sqrt(max(0.0, 0.5 * (1.0 - pan)))
    gr = math.sqrt(max(0.0, 0.5 * (1.0 + pan)))
    buf_l[dst0:i1] += seg * gl
    buf_r[dst0:i1] += seg * gr


def synth_pluck(midi: int, dur: float, bright: float = 0.42) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    f = midi_to_hz(midi)
    env = np.minimum(1.0, t / 0.008) * np.exp(-5.0 * t / max(0.15, dur))
    sig = (
        0.64 * np.sin(2 * np.pi * f * t)
        + bright * 0.24 * np.sin(2 * np.pi * f * 2.0 * t) * np.exp(-6.0 * t)
        + bright * 0.12 * np.sin(2 * np.pi * f * 3.0 * t) * np.exp(-10.0 * t)
    )
    return sig * env


def synth_pad_chord(midis, dur: float, beat_pulse: bool = True) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    sig = np.zeros(n, dtype=np.float64)
    for m in midis:
        f = midi_to_hz(m)
        sig += 0.46 * np.sin(2 * np.pi * f * t)
        sig += 0.24 * np.sin(2 * np.pi * (f * 1.002) * t + 0.35)
        sig += 0.05 * np.sin(2 * np.pi * (f * 2.0) * t)
    sig /= max(1, len(midis))
    env = np.minimum(1.0, t / 0.09) * np.minimum(1.0, np.maximum(0.0, (dur - t) / 0.14))
    if beat_pulse:
        phase = (t % BEAT) / BEAT
        pump = 0.78 + 0.22 * np.minimum(1.0, phase / 0.38)
        env = env * pump
    return sig * env


def synth_bass(midi: int, dur: float) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    f = midi_to_hz(midi)
    env = np.minimum(1.0, t / 0.01) * np.exp(-4.2 * t / max(0.18, dur))
    sig = 0.80 * np.sin(2 * np.pi * f * t) + 0.20 * np.sin(2 * np.pi * 2.0 * f * t) * np.exp(-5.5 * t)
    return sig * env


def synth_kick() -> np.ndarray:
    n = int(SR * 0.16)
    t = np.arange(n, dtype=np.float64) / SR
    freq = 52.0 + 105.0 * np.exp(-32.0 * t)
    phase = 2.0 * np.pi * np.cumsum(freq) / SR
    return np.sin(phase) * np.exp(-17.0 * t)


def synth_hat(open_hat: bool = False) -> np.ndarray:
    dur = 0.11 if open_hat else 0.04
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    rng = np.random.default_rng(42 if open_hat else 7)
    hp = np.diff(np.diff(rng.standard_normal(n), prepend=0.0), prepend=0.0)
    hp /= np.max(np.abs(hp)) + 1e-6
    return hp * np.exp((-18.0 if open_hat else -60.0) * t)


def synth_chime_arpeggio(notes, step: float = 0.065) -> np.ndarray:
    total = int(SR * (step * len(notes) + 0.35))
    out = np.zeros(total, dtype=np.float64)
    for idx, m in enumerate(notes):
        s = synth_pluck(m, 0.34, bright=0.6)
        i0 = int(idx * step * SR)
        i1 = min(total, i0 + len(s))
        out[i0:i1] += s[: i1 - i0] * 0.55
    return out


def decode_mp3_stereo(path: Path) -> Tuple[np.ndarray, np.ndarray]:
    """用 ffmpeg 解码真实小只芋 MP3 切片为 44100Hz 立体声 float64"""
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(path),
        "-f", "f32le", "-acodec", "pcm_f32le", "-ac", "2", "-ar", str(SR), "-",
    ]
    raw = subprocess.check_output(cmd)
    arr = np.frombuffer(raw, dtype=np.float32).astype(np.float64)
    if len(arr) < 2:
        return np.zeros(1), np.zeros(1)
    l = arr[0::2]
    r = arr[1::2]
    peak = max(np.max(np.abs(l)), np.max(np.abs(r)), 1e-6)
    scale = min(1.0, 0.92 / peak)
    return l * scale, r * scale


def main():
    buf_l = np.zeros(N_SAMPLES, dtype=np.float64)
    buf_r = np.zeros(N_SAMPLES, dtype=np.float64)

    # 温暖日系大调循环和弦进行：Fmaj7 -> G6 -> Em7 -> Am7 (每小节 4 拍)
    chords = [
        ([65, 69, 72, 76], 41),  # Fmaj7
        ([67, 71, 74, 76], 43),  # G6
        ([64, 67, 71, 74], 40),  # Em7
        ([69, 72, 76, 79], 45),  # Am7
        ([62, 65, 69, 72], 38),  # Dm7
        ([67, 71, 74, 77], 43),  # G7
        ([60, 64, 67, 71], 48),  # Cmaj7
        ([60, 64, 67, 72], 48),  # C
    ]

    melody_a = [
        (0, 76, 1.5), (1.5, 79, 1.0), (2.5, 81, 1.5), (4.0, 79, 1.0), (5.0, 76, 1.0), (6.0, 74, 2.0),
        (8.0, 74, 1.5), (9.5, 76, 1.0), (10.5, 79, 1.5), (12.0, 76, 1.0), (13.0, 72, 1.5), (14.5, 74, 1.5),
    ]
    melody_b = [
        (0, 81, 1.0), (1.0, 84, 1.0), (2.0, 83, 1.0), (3.0, 79, 1.0),
        (4.0, 76, 1.5), (5.5, 79, 1.0), (6.5, 81, 1.5),
        (8.0, 79, 1.0), (9.0, 76, 1.0), (10.0, 74, 1.0), (11.0, 72, 1.0),
        (12.0, 74, 1.5), (13.5, 76, 1.0), (14.5, 72, 1.5),
    ]

    kick = synth_kick()
    hat_c = synth_hat(False)
    hat_o = synth_hat(True)

    bar_dur = 4.0 * BEAT
    n_bars = int(DURATION / bar_dur) + 1

    for bar in range(n_bars):
        t0 = bar * bar_dur
        if t0 >= DURATION - 1.0:
            break
        chord_notes, bass_midi = chords[bar % len(chords)]
        # 尾声 116s 之后更柔和空灵，不加鼓点
        is_outro = t0 >= 115.0
        is_intro = t0 < 8.0

        pad = synth_pad_chord(chord_notes, bar_dur + 0.08, beat_pulse=not is_outro)
        add_stereo(buf_l, buf_r, t0, pad, pan=0.0, gain=0.16 if not is_outro else 0.13)

        if not is_outro:
            # 轻柔贝斯
            add_stereo(buf_l, buf_r, t0, synth_bass(bass_midi, BEAT * 1.8), pan=0.0, gain=0.22)
            add_stereo(buf_l, buf_r, t0 + 2.0 * BEAT, synth_bass(bass_midi + 7, BEAT * 1.4), pan=0.0, gain=0.18)

            # 柔和八音盒分解和弦
            for step_i in range(8):
                m = chord_notes[step_i % len(chord_notes)] + (12 if step_i >= 4 else 0)
                pan = -0.35 if step_i % 2 == 0 else 0.35
                add_stereo(buf_l, buf_r, t0 + step_i * STEP, synth_pluck(m, STEP * 1.7, bright=0.35), pan=pan, gain=0.075)

        if not is_intro and not is_outro:
            # 轻盈节奏鼓组
            for b in range(4):
                bt = t0 + b * BEAT
                if b in (0, 2):
                    add_stereo(buf_l, buf_r, bt, kick, pan=0.0, gain=0.20)
                add_stereo(buf_l, buf_r, bt + 0.5 * BEAT, hat_o if b == 3 else hat_c, pan=0.18, gain=0.065)

        # 每 4 小节交替主旋律 A / B
        if bar % 4 == 0 and not is_outro:
            mel = melody_a if (bar // 4) % 2 == 0 else melody_b
            for beat_off, m, b_len in mel:
                st = t0 + beat_off * BEAT
                if st < 115.0:
                    add_stereo(buf_l, buf_r, st, synth_pluck(m, b_len * BEAT * 1.15, bright=0.52), pan=0.06, gain=0.17)

    # 章节切换轻盈风铃点缀
    scene_cuts = [0.2, 10.0, 24.0, 36.0, 52.0, 68.0, 84.0, 102.0, 116.0]
    chime_up = synth_chime_arpeggio([72, 76, 79, 84], step=0.055)
    for ct in scene_cuts:
        add_stereo(buf_l, buf_r, ct, chime_up, pan=0.0, gain=0.18)

    # 柔和 BGM 淡入淡出
    fade_in_n = int(SR * 0.8)
    buf_l[:fade_in_n] *= np.linspace(0.0, 1.0, fade_in_n)
    buf_r[:fade_in_n] *= np.linspace(0.0, 1.0, fade_in_n)
    fade_out_n = int(SR * 3.5)
    buf_l[-fade_out_n:] *= np.linspace(1.0, 0.0, fade_out_n)
    buf_r[-fade_out_n:] *= np.linspace(1.0, 0.0, fade_out_n)

    # 混入 3 段真实小只芋原声切片（播放时平滑闪避 BGM 到 32%，突出原声！）
    voice_cues = [
        (39.2, SOUNDBOARD_DIR / "曼波" / "曼波1.MP3", 0.95),
        (74.2, SOUNDBOARD_DIR / "盒盒盒" / "笑1.mp3", 0.95),
        (117.6, SOUNDBOARD_DIR / "_exit" / "撤离撤离.MP3", 0.98),
    ]
    for start_s, mp3_path, v_gain in voice_cues:
        if not mp3_path.exists():
            continue
        vl, vr = decode_mp3_stereo(mp3_path)
        i0 = int(round(start_s * SR))
        i1 = min(N_SAMPLES, i0 + len(vl))
        if i1 <= i0:
            continue
        # 构造平滑 Ducking 包络
        pad_n = int(SR * 0.25)
        d0 = max(0, i0 - pad_n)
        d1 = min(N_SAMPLES, i1 + pad_n)
        duck = np.ones(d1 - d0, dtype=np.float64)
        a_end = min(len(duck), i0 - d0)
        b_start = max(a_end, i1 - d0)
        if a_end > 0:
            duck[:a_end] = np.linspace(1.0, 0.30, a_end)
        duck[a_end:b_start] = 0.30
        if b_start < len(duck):
            duck[b_start:] = np.linspace(0.30, 1.0, len(duck) - b_start)
        buf_l[d0:d1] *= duck
        buf_r[d0:d1] *= duck

        seg_len = i1 - i0
        buf_l[i0:i1] += vl[:seg_len] * v_gain
        buf_r[i0:i1] += vr[:seg_len] * v_gain

    # 轻柔限幅归一化，保证温暖响亮不爆音
    peak = max(np.max(np.abs(buf_l)), np.max(np.abs(buf_r)), 1e-6)
    norm = 0.88 / peak
    buf_l = np.tanh(buf_l * norm * 1.08) * 0.92
    buf_r = np.tanh(buf_r * norm * 1.08) * 0.92

    interleaved = np.empty(N_SAMPLES * 2, dtype=np.int16)
    interleaved[0::2] = np.clip(buf_l * 32767.0, -32767, 32767).astype(np.int16)
    interleaved[1::2] = np.clip(buf_r * 32767.0, -32767, 32767).astype(np.int16)

    PROMO_DIR.mkdir(parents=True, exist_ok=True)
    with wave.open(str(OUT_WAV), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(interleaved.tobytes())
    print(f"BGM_V2_DONE: {OUT_WAV} ({DURATION:.1f}s)")


if __name__ == "__main__":
    main()
