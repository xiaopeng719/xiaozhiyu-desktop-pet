# -*- coding: utf-8 -*-
"""
为「小只芋桌宠」40 秒宣传 PV 合成原创 128 BPM 立体声日系软萌樱花流行 BGM + 分镜卡点音效
输出：promo_video/promo_bgm.wav (44100 Hz, 16-bit Stereo, 40.0s)
"""

import math
import wave
from pathlib import Path
import numpy as np

SR = 44100
DURATION = 40.0
N_SAMPLES = int(SR * DURATION)
BPM = 128.0
BEAT = 60.0 / BPM  # 0.46875s
STEP = BEAT / 2.0  # Eighth note = 0.234375s


def midi_to_hz(midi: int) -> float:
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


def add_stereo(buf_l: np.ndarray, buf_r: np.ndarray, start_s: float, sig: np.ndarray, pan: float = 0.0, gain: float = 1.0):
    """pan: -1.0 (left) .. +1.0 (right)"""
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


def synth_pluck(midi: int, dur: float, bright: float = 0.45) -> np.ndarray:
    """清脆可爱的八音盒/电钢风主旋律音色"""
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    f = midi_to_hz(midi)
    env = np.minimum(1.0, t / 0.008) * np.exp(-5.2 * t / max(0.15, dur))
    wave_sig = (
        0.62 * np.sin(2 * np.pi * f * t)
        + bright * 0.26 * np.sin(2 * np.pi * f * 2.0 * t) * np.exp(-6.0 * t)
        + bright * 0.12 * np.sin(2 * np.pi * f * 3.0 * t) * np.exp(-10.0 * t)
        + 0.05 * np.sin(2 * np.pi * f * 4.0 * t) * np.exp(-14.0 * t)
    )
    return wave_sig * env


def synth_pad_chord(midis, dur: float, beat_pulse: bool = True) -> np.ndarray:
    """温暖柔和的日系电音铺底和弦（带轻微四分音符呼吸律动）"""
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    sig = np.zeros(n, dtype=np.float64)
    for m in midis:
        f = midi_to_hz(m)
        # 轻微 detune 营造宽广柔和的立体感
        sig += 0.45 * np.sin(2 * np.pi * f * t)
        sig += 0.25 * np.sin(2 * np.pi * (f * 1.0025) * t + 0.4)
        sig += 0.14 * np.sin(2 * np.pi * (f * 2.0) * t) * 0.35
    sig /= max(1, len(midis))
    env = np.minimum(1.0, t / 0.08) * np.minimum(1.0, np.maximum(0.0, (dur - t) / 0.12))
    if beat_pulse:
        phase = (t % BEAT) / BEAT
        pump = 0.72 + 0.28 * np.minimum(1.0, phase / 0.35)
        env = env * pump
    return sig * env


def synth_bass(midi: int, dur: float) -> np.ndarray:
    """圆润有弹性的可爱低音"""
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    f = midi_to_hz(midi)
    env = np.minimum(1.0, t / 0.008) * np.exp(-4.5 * t / max(0.18, dur))
    sig = 0.78 * np.sin(2 * np.pi * f * t) + 0.22 * np.sin(2 * np.pi * 2.0 * f * t) * np.exp(-5.0 * t)
    return sig * env


def synth_kick() -> np.ndarray:
    dur = 0.18
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    freq = 54.0 + 115.0 * np.exp(-32.0 * t)
    phase = 2.0 * np.pi * np.cumsum(freq) / SR
    env = np.exp(-16.0 * t)
    return np.sin(phase) * env


def synth_hat(open_hat: bool = False) -> np.ndarray:
    dur = 0.13 if open_hat else 0.045
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    rng = np.random.default_rng(42 if open_hat else 7)
    noise = rng.standard_normal(n)
    # 简易高通滤波使踩镲清脆轻盈
    hp = np.diff(noise, prepend=0.0)
    hp = np.diff(hp, prepend=0.0)
    hp /= (np.max(np.abs(hp)) + 1e-6)
    decay = 18.0 if open_hat else 58.0
    return hp * np.exp(-decay * t)


def synth_clap() -> np.ndarray:
    dur = 0.14
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    rng = np.random.default_rng(99)
    noise = rng.standard_normal(n)
    bp = np.diff(noise, prepend=0.0)
    bp /= (np.max(np.abs(bp)) + 1e-6)
    env = (
        np.exp(-45.0 * t)
        + 0.7 * np.exp(-45.0 * np.maximum(0.0, t - 0.012)) * (t >= 0.012)
        + 0.45 * np.exp(-22.0 * np.maximum(0.0, t - 0.022)) * (t >= 0.022)
    )
    return bp * env * 0.55


def synth_chime_sfx(notes, note_step: float = 0.065) -> np.ndarray:
    total = note_step * len(notes) + 0.45
    n = int(SR * total)
    out = np.zeros(n, dtype=np.float64)
    for idx, m in enumerate(notes):
        seg = synth_pluck(m, 0.36, bright=0.65)
        i0 = int(idx * note_step * SR)
        i1 = min(n, i0 + len(seg))
        out[i0:i1] += seg[: i1 - i0] * 0.55
    return out


def synth_pop_sfx() -> np.ndarray:
    dur = 0.11
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    freq = 640.0 + 520.0 * (t / dur)
    phase = 2.0 * np.pi * np.cumsum(freq) / SR
    env = np.minimum(1.0, t / 0.005) * np.exp(-26.0 * t)
    return np.sin(phase) * env


def build_bgm(out_path: Path):
    buf_l = np.zeros(N_SAMPLES, dtype=np.float64)
    buf_r = np.zeros(N_SAMPLES, dtype=np.float64)

    # F 大调日系王道进行：BbMaj7 -> C7 -> Am7 -> Dm7 | Gm7 -> C7 -> FMaj7 -> F7
    chords_8bar = [
        ([58, 62, 65, 69], 46),  # BbMaj7
        ([60, 64, 67, 70], 48),  # C7
        ([57, 60, 64, 67], 45),  # Am7
        ([62, 65, 69, 72], 50),  # Dm7
        ([55, 58, 62, 65], 43),  # Gm7
        ([60, 64, 67, 70], 48),  # C7
        ([53, 57, 60, 64], 41),  # FMaj7
        ([53, 57, 60, 65], 41),  # F6/add9
    ]

    # 8 小节（64 个八分音符）欢快俏皮的萌系旋律主题 A & B
    melody_a = [
        # Bar 1 (BbMaj7)
        74, 0, 77, 79, 81, 0, 79, 77,
        # Bar 2 (C7)
        79, 0, 77, 76, 72, 0, 74, 76,
        # Bar 3 (Am7)
        77, 0, 76, 72, 69, 0, 72, 76,
        # Bar 4 (Dm7)
        74, 0, 0, 72, 74, 0, 77, 0,
        # Bar 5 (Gm7)
        79, 0, 77, 74, 70, 0, 74, 77,
        # Bar 6 (C7)
        76, 0, 77, 79, 84, 0, 81, 79,
        # Bar 7 (FMaj7)
        81, 0, 79, 77, 72, 0, 74, 77,
        # Bar 8 (F)
        77, 0, 0, 0, 72, 74, 77, 0,
    ]

    melody_b = [
        # 更灵动高亢的副歌段（展示三形态 & 开播高潮）
        86, 0, 84, 81, 86, 0, 84, 81,
        84, 0, 81, 79, 79, 0, 81, 84,
        81, 0, 79, 76, 72, 0, 76, 79,
        81, 0, 77, 74, 74, 0, 77, 81,
        79, 0, 81, 82, 81, 0, 79, 77,
        79, 0, 81, 84, 86, 0, 84, 79,
        81, 0, 77, 74, 72, 0, 77, 79,
        81, 0, 84, 0, 89, 0, 0, 0,
    ]

    kick = synth_kick()
    hat_c = synth_hat(False)
    hat_o = synth_hat(True)
    clap = synth_clap()

    total_bars = 21  # 21 * 1.875s = 39.375s，尾音自然延续到 40.0s
    for bar in range(total_bars):
        bar_t = bar * 4 * BEAT
        chord_notes, bass_root = chords_8bar[bar % 8]
        is_intro = (bar < 2)
        is_outro = (bar >= 19)

        # 1. 温暖和弦铺底
        pad_gain = 0.24 if not is_intro else 0.20
        pad = synth_pad_chord(chord_notes, 4 * BEAT + 0.08, beat_pulse=not is_outro)
        add_stereo(buf_l, buf_r, bar_t, pad, pan=-0.12, gain=pad_gain)
        add_stereo(buf_l, buf_r, bar_t + 0.01, pad, pan=0.12, gain=pad_gain)

        # 2. 分解琶音点缀（八分音符闪烁感）
        for s in range(8):
            arp_m = chord_notes[s % len(chord_notes)] + 12
            arp_sig = synth_pluck(arp_m, 0.24, bright=0.35)
            pan = -0.45 if s % 2 == 0 else 0.45
            add_stereo(buf_l, buf_r, bar_t + s * STEP, arp_sig, pan=pan, gain=0.11 if not is_outro else 0.09)

        # 3. 弹性低音（前 2 小节轻柔进入，之后八度跳动）
        if not is_outro:
            bass_pat = [(0, bass_root), (2, bass_root + 12), (4, bass_root), (6, bass_root + 7)]
            for s, bm in bass_pat:
                bg = 0.28 if not is_intro else 0.16
                add_stereo(buf_l, buf_r, bar_t + s * STEP, synth_bass(bm, 0.36), pan=0.0, gain=bg)
        else:
            add_stereo(buf_l, buf_r, bar_t, synth_bass(bass_root, 1.4), pan=0.0, gain=0.22)

        # 4. 轻快软鼓组（第 2 小节起渐入，最后 2 小节收束）
        if 2 <= bar < 19:
            for b in range(4):
                bt = bar_t + b * BEAT
                add_stereo(buf_l, buf_r, bt, kick, pan=0.0, gain=0.34)
                if b in (1, 3):
                    add_stereo(buf_l, buf_r, bt, clap, pan=0.08, gain=0.20)
                add_stereo(buf_l, buf_r, bt, hat_c, pan=-0.22, gain=0.07)
                add_stereo(buf_l, buf_r, bt + STEP, hat_o if b == 3 else hat_c, pan=0.22, gain=0.085)

        # 5. 主旋律（第 2~9 小节主题 A，10~17 小节高潮主题 B，18~20 小节温柔收尾）
        if 2 <= bar < 18:
            mel = melody_a if bar < 10 else melody_b
            m_bar = (bar - 2) % 8
            for s in range(8):
                note = mel[m_bar * 8 + s]
                if note > 0:
                    st = bar_t + s * STEP
                    sig = synth_pluck(note, 0.42, bright=0.58)
                    add_stereo(buf_l, buf_r, st, sig, pan=-0.10, gain=0.32)
                    # 柔和乒乓延迟回声
                    add_stereo(buf_l, buf_r, st + STEP * 1.5, sig, pan=0.38, gain=0.10)
        elif bar == 19:
            # 结尾温暖落幕旋律 F-G-A-C-F
            for idx, m in enumerate([77, 79, 81, 84, 89]):
                add_stereo(buf_l, buf_r, bar_t + idx * STEP, synth_pluck(m, 0.85, bright=0.5), pan=0.0, gain=0.28)

    # 6. 精准同步视频分镜的轻快转场与互动音效
    transition_times = [0.25, 5.5, 12.5, 25.0, 30.5, 35.0]
    trans_sfx = synth_chime_sfx([77, 81, 84], note_step=0.055)
    for tt in transition_times:
        add_stereo(buf_l, buf_r, tt, trans_sfx, pan=0.15, gain=0.30)

    # Scene 3 鼠标点击与投喂奶茶轻快 Pop 音
    pop = synth_pop_sfx()
    for pt in [13.4, 14.9, 16.4, 17.7]:
        add_stereo(buf_l, buf_r, pt, pop, pan=0.0, gain=0.36)

    # Scene 4 B站 LIVE 开播闪亮提示音（19.5s）
    live_sfx = synth_chime_sfx([76, 79, 84, 88], note_step=0.07)
    add_stereo(buf_l, buf_r, 19.55, live_sfx, pan=0.0, gain=0.45)

    # 开头 0.25s 淡入 + 结尾 1.6s 自然淡出
    fade_in = int(0.25 * SR)
    fade_out = int(1.6 * SR)
    buf_l[:fade_in] *= np.linspace(0.0, 1.0, fade_in)
    buf_r[:fade_in] *= np.linspace(0.0, 1.0, fade_in)
    buf_l[-fade_out:] *= np.linspace(1.0, 0.0, fade_out)
    buf_r[-fade_out:] *= np.linspace(1.0, 0.0, fade_out)

    # 柔和限幅与峰值归一化（-1.2 dBFS，干净不爆音）
    peak = max(float(np.max(np.abs(buf_l))), float(np.max(np.abs(buf_r))), 1e-6)
    scale = 0.86 / peak
    buf_l = np.tanh(buf_l * scale * 1.08) * 0.92
    buf_r = np.tanh(buf_r * scale * 1.08) * 0.92

    interleaved = np.empty(N_SAMPLES * 2, dtype=np.int16)
    interleaved[0::2] = np.clip(buf_l * 32767.0, -32767, 32767).astype(np.int16)
    interleaved[1::2] = np.clip(buf_r * 32767.0, -32767, 32767).astype(np.int16)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(interleaved.tobytes())
    print(f"BGM synthesized cleanly: {out_path} ({DURATION}s stereo 44.1kHz)")


if __name__ == "__main__":
    out = Path(r"d:\antigravity\新建文件夹\xiaozhiyu_pet\promo_video\promo_bgm.wav")
    build_bgm(out)
