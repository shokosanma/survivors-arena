#!/usr/bin/env python3
"""90 年代电子音游戏 BGM 生成器。

用法::

    python3 tools/make_bgm.py --out assets/audio
    python3 tools/make_bgm.py --out assets/audio --stems assets/artifacts/audio

不依赖任何外部 API：所有音色都是这里用 numpy 加法合成出来的方波 / 锯齿波 /
脉冲波，再经低通、延迟、混响与侧链泵感（sidechain），得到 90 年代 Eurodance /
Trance / Synthwave 那套电子质感。

信号链（每一首曲子共用）::

    鼓组 ──────────► drums  ┐
    贝斯 ◄─侧链泵感─┘        │
    铺底 / 琶音 / 主旋律 ◄────┤► 总线 ─► 软限幅 ─► 归一化 ─► MP3
             └─► 延迟 / 混响发送 ┘
"""

from __future__ import annotations

import argparse
import math
import os
import sys

import numpy as np
from scipy.signal import fftconvolve, lfilter

SR = 44100

# --------------------------------------------------------------------------
# 基础工具
# --------------------------------------------------------------------------

_NOTE_BASE = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}


def note_midi(name: str) -> int:
    """把 'A4' / 'C#3' / 'Eb2' 解析成 MIDI 音高。"""
    name = name.strip()
    letter = name[0].upper()
    offset = 0
    idx = 1
    if len(name) > 1 and name[1] in '#b':
        offset = 1 if name[1] == '#' else -1
        idx = 2
    octave = int(name[idx:])
    return (octave + 1) * 12 + _NOTE_BASE[letter] + offset


def midi_hz(midi: float) -> float:
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


def adsr(n: int, sr: int, attack: float, decay: float, sustain: float,
         release: float, curve: float = 1.6) -> np.ndarray:
    """线性段落的 ADSR 包络，峰值归一到 1。"""
    if n <= 0:
        return np.zeros(0)
    na = max(1, int(attack * sr))
    nd = max(1, int(decay * sr))
    nr = max(1, int(release * sr))
    na = min(na, n)
    nd = min(nd, max(1, n - na))
    nr = min(nr, max(1, n - na - nd))
    ns = max(0, n - na - nd - nr)

    env = np.zeros(n)
    pos = 0
    env[pos:pos + na] = np.linspace(0.0, 1.0, na, endpoint=False) ** (1.0 / curve)
    pos += na
    env[pos:pos + nd] = 1.0 + (sustain - 1.0) * np.linspace(0.0, 1.0, nd) ** 0.7
    pos += nd
    env[pos:pos + ns] = sustain
    pos += ns
    env[pos:pos + nr] = sustain * np.linspace(1.0, 0.0, nr) ** 0.8
    return env


def _wave_norm(shape: str, harmonics: int) -> float:
    if shape == 'sine':
        return 1.0
    total = 0.0
    for h in range(1, harmonics + 1):
        if shape == 'saw':
            total += 1.0 / h
        elif shape == 'square' and h % 2 == 1:
            total += 1.0 / h
        elif shape == 'tri':
            total += 1.0 / (h * h)
        elif shape == 'pulse' and h % 3 == 1:
            total += 1.0 / h
    return total or 1.0


def _naive_wave(cycles: np.ndarray, shape: str) -> np.ndarray:
    """朴素锯齿/方波（不抗混叠，但真模拟合成器也是这样混叠的）。"""
    if shape == 'saw':
        return _sawtooth(cycles, 1.0)
    if shape == 'square':
        return _square(cycles, 0.5)
    if shape == 'pulse':
        return _square(cycles, 0.25)
    if shape == 'tri':
        return _sawtooth(cycles, 0.5)
    return np.sin(cycles * 2.0 * np.pi)


def _naive_wave(cycles: np.ndarray, shape: str) -> np.ndarray:
    """朴素锯齿/方波（不抗混叠，但真模拟合成器也是这样混叠的）。"""
    frac = cycles - np.floor(cycles)
    if shape == 'saw':
        return 2.0 * frac - 1.0
    if shape == 'square':
        return np.where(frac < 0.5, 1.0, -1.0)
    if shape == 'pulse':
        return np.where(frac < 0.25, 1.0, -1.0)
    if shape == 'tri':
        return 2.0 * np.abs(2.0 * frac - 1.0) - 1.0
    return np.sin(cycles * 2.0 * np.pi)


def wave_from_freq(freq: np.ndarray, shape: str, harmonics: int = 12,
                   sr: int = SR, oversample: int = 2,
                   phase_offset: float = 0.0) -> np.ndarray:
    """由频率曲线合成波形。

    先在 oversample 倍采样率下生成朴素波形，再低通抽取——既保留模拟合成器
    那种带混叠的毛边，又不会把高频折回到可听频段。频率是逐样本累加的，
    所以滑音（portamento）和颤音都天然可用。
    """
    n = len(freq)
    if shape == 'sine':
        return np.sin(phase_of(freq, sr) + phase_offset)
    if oversample <= 1:
        return _naive_wave((phase_of(freq, sr) + phase_offset) / (2.0 * np.pi), shape)

    n_os = n * oversample
    f0 = float(freq[0])
    if np.all(freq == f0):
        # 常量频率：直接按超采样时钟累加周期，省掉插值
        cycles = np.arange(n_os) * (f0 / (sr * oversample))
    else:
        grid = np.arange(n_os) / oversample
        freq_os = np.interp(grid, np.arange(n), freq)
        cycles = np.cumsum(freq_os) / sr
    sig = _naive_wave(cycles + phase_offset / (2.0 * np.pi), shape)
    sig = lowpass(sig, 0.45 * sr, sr * oversample, order=4)
    return sig[::oversample][:n]


def phase_of(freq_curve: np.ndarray, sr: int) -> np.ndarray:
    return 2.0 * np.pi * np.cumsum(freq_curve) / sr


def _biquad_lp(cutoff: float, sr: int, q: float = 0.7071):
    """RBJ 低通双二阶系数（比 scipy.signal.butter 快两个数量级）。"""
    w0 = 2.0 * math.pi * cutoff / sr
    cw = math.cos(w0)
    alpha = math.sin(w0) / (2.0 * q)
    a0 = 1.0 + alpha
    b = np.array([(1.0 - cw) / 2.0, 1.0 - cw, (1.0 - cw) / 2.0]) / a0
    a = np.array([1.0, -2.0 * cw / a0, (1.0 - alpha) / a0])
    return b, a


def _biquad_hp(cutoff: float, sr: int, q: float = 0.7071):
    """RBJ 高通双二阶系数。"""
    w0 = 2.0 * math.pi * cutoff / sr
    cw = math.cos(w0)
    alpha = math.sin(w0) / (2.0 * q)
    a0 = 1.0 + alpha
    b = np.array([(1.0 + cw) / 2.0, -(1.0 + cw), (1.0 + cw) / 2.0]) / a0
    a = np.array([1.0, -2.0 * cw / a0, (1.0 - alpha) / a0])
    return b, a


def lowpass(x: np.ndarray, cutoff: float, sr: int, order: int = 4) -> np.ndarray:
    """低通滤波器（order>=4 时级联两个双二阶，斜率更陡）。"""
    cutoff = float(np.clip(cutoff, 20.0, sr * 0.47))
    b, a = _biquad_lp(cutoff, sr)
    out = lfilter(b, a, x)
    if order >= 4:
        out = lfilter(b, a, out)
    return out


def highpass(x: np.ndarray, cutoff: float, sr: int, order: int = 4) -> np.ndarray:
    """高通滤波器。"""
    cutoff = float(np.clip(cutoff, 10.0, sr * 0.47))
    b, a = _biquad_hp(cutoff, sr)
    out = lfilter(b, a, x)
    if order >= 4:
        out = lfilter(b, a, out)
    return out


def tv_lowpass(x: np.ndarray, cutoff_curve: np.ndarray, sr: int,
               order: int = 2, block: int = 2048) -> np.ndarray:
    """截止频率随时间变化的低通（滤波器扫描），按块处理并保留状态。"""
    out = np.empty_like(x)
    zi = None
    n = len(x)
    for s in range(0, n, block):
        e = min(n, s + block)
        fc = float(np.median(cutoff_curve[s:e]))
        fc = float(np.clip(fc, 30.0, sr * 0.45))
        b, a = _biquad_lp(fc, sr)
        if zi is None:
            zi = np.zeros(2)
        out[s:e], zi = lfilter(b, a, x[s:e], zi=zi)
    return out


def soft_clip(x: np.ndarray, drive: float = 1.15) -> np.ndarray:
    return np.tanh(x * drive) / math.tanh(drive)


def mix_into(buf: np.ndarray, start: int, x: np.ndarray, pan: float = 0.0) -> None:
    """把单声道片段按声像写进立体声 buffer。"""
    if len(x) == 0:
        return
    end = start + len(x)
    if end > buf.shape[1]:
        x = x[:max(0, buf.shape[1] - start)]
        end = start + len(x)
    if len(x) == 0 or start >= buf.shape[1]:
        return
    pan = float(np.clip(pan, -1.0, 1.0))
    left = math.cos((pan + 1.0) * math.pi / 4.0)
    right = math.sin((pan + 1.0) * math.pi / 4.0)
    buf[0, start:end] += x * left
    buf[1, start:end] += x * right


# --------------------------------------------------------------------------
# 音色
# --------------------------------------------------------------------------

def render_voice(buf: np.ndarray, sr: int, start: int, freq_curve: np.ndarray,
                 env: np.ndarray, shape: str = 'saw', harmonics: int = 12,
                 gain: float = 1.0, pan: float = 0.0, unison: int = 1,
                 detune_cents: float = 0.0, cutoff: float = 0.0, seed: int = 0) -> None:
    """渲染一个声部，写进立体声 buffer。

    unison 分音先叠加成一个单声道信号，再统一过低通——和真实合成器一样，
    滤波器作用在叠加之后的和声上，超锯波的厚度不会被滤掉。
    """
    n = len(freq_curve)
    if n <= 0:
        return
    rng = np.random.default_rng(seed)
    total = np.zeros(n)
    count = max(1, unison)
    for k in range(count):
        offset = 0.0 if count == 1 else (k - (count - 1) / 2.0) * detune_cents
        freq = freq_curve * (2.0 ** (offset / 1200.0))
        offset_phase = rng.uniform(0.0, 2.0 * np.pi)
        total += wave_from_freq(freq, shape, harmonics, sr, 2, offset_phase)
    if count > 1:
        total /= math.sqrt(count)
    if cutoff > 0:
        freq = np.maximum(freq_curve, 1.0)
        # 截止频率随音高走：低音更暗、高音更亮，手感像一台模拟合成器
        curve = cutoff * (0.55 + 0.75 * np.clip(freq / 880.0, 0.25, 2.2))
        curve = np.clip(curve, 120.0, sr * 0.45)
        total = tv_lowpass(total, curve, sr)
    total *= env * gain
    mix_into(buf, start, total, pan)


def render_tone(buf: np.ndarray, sr: int, start: int, freq_curve: np.ndarray,
                dur: float, shape: str = 'saw', harmonics: int = 12, gain: float = 1.0,
                pan: float = 0.0, attack: float = 0.005, decay: float = 0.08,
                sustain: float = 0.7, release: float = 0.08, unison: int = 1,
                detune_cents: float = 0.0, cutoff: float = 0.0, seed: int = 0) -> None:
    """渲染一个带包络与可选低通的音符。"""
    n = int(dur * sr)
    if n <= 0:
        return
    env = adsr(n, sr, attack, decay, sustain, release)
    render_voice(buf, sr, start, freq_curve[:n], env, shape, harmonics, gain, pan,
                 unison, detune_cents, cutoff, seed)


def render_note(buf: np.ndarray, sr: int, start: int, midi: float, dur: float,
                glide_from: float = 0.0, **kwargs) -> None:
    """以 MIDI 音高渲染一个音符，可带滑音（glide_from 为滑音起点音高）。"""
    n = int(dur * sr)
    if n <= 0:
        return
    target = midi_hz(midi)
    if glide_from:
        freq = np.linspace(midi_hz(glide_from), target, n, endpoint=False)
        freq = np.minimum(freq, sr * 0.45)
    else:
        freq = np.full(n, target)
    render_tone(buf, sr, start, freq, dur, **kwargs)


# --------------------------------------------------------------------------
# 鼓组
# --------------------------------------------------------------------------

def _noise(n: int, seed: int) -> np.ndarray:
    return np.random.default_rng(seed).normal(0.0, 1.0, n)


def kick(sr: int, decay: float = 0.34, start_hz: float = 165.0, end_hz: float = 46.0,
         seed: int = 0) -> np.ndarray:
    n = int(sr * decay)
    t = np.arange(n) / sr
    freq = end_hz + (start_hz - end_hz) * np.exp(-t / 0.028)
    body = np.sin(2.0 * np.pi * np.cumsum(freq) / sr)
    body *= np.exp(-t / (decay * 0.42))
    click = highpass(_noise(n, seed), 2500.0, sr) * np.exp(-t / 0.0035) * 0.5
    return body * 0.95 + click


def snare(sr: int, decay: float = 0.20, tone_hz: float = 195.0, seed: int = 1) -> np.ndarray:
    n = int(sr * decay)
    t = np.arange(n) / sr
    noise = highpass(_noise(n, seed), 1400.0, sr)
    body = np.sin(2.0 * np.pi * tone_hz * t) * np.exp(-t / (decay * 0.20)) * 0.55
    env = np.exp(-t / (decay * 0.34))
    return (noise * 0.85 + body) * env


def clap(sr: int, seed: int = 2) -> np.ndarray:
    n = int(sr * 0.30)
    t = np.arange(n) / sr
    out = np.zeros(n)
    noise = highpass(_noise(n, seed), 1100.0, sr)
    for offset, gain in ((0.0, 1.0), (0.011, 0.8), (0.022, 0.6)):
        i = int(offset * sr)
        seg = noise[i:] * np.exp(-np.arange(len(noise) - i) / sr / 0.012) * gain
        out[i:] += seg
    out += noise * np.exp(-t / 0.09) * 0.35
    return out


def hat(sr: int, open_hat: bool = False, seed: int = 3) -> np.ndarray:
    decay = 0.22 if open_hat else 0.045
    n = int(sr * decay)
    t = np.arange(n) / sr
    noise = highpass(_noise(n, seed), 7000.0, sr, order=4)
    env = np.exp(-t / (decay * 0.30))
    return noise * env * (0.9 if open_hat else 0.55)


def ride(sr: int, seed: int = 4) -> np.ndarray:
    decay = 0.9
    n = int(sr * decay)
    t = np.arange(n) / sr
    out = highpass(_noise(n, seed), 5000.0, sr, order=4) * np.exp(-t / 0.22) * 0.25
    for hz, gain in ((1180.0, 0.10), (1670.0, 0.08), (2410.0, 0.06), (3320.0, 0.04)):
        out += np.sin(2.0 * np.pi * hz * t) * np.exp(-t / 0.35) * gain
    return out


def crash(sr: int, seed: int = 5) -> np.ndarray:
    decay = 1.8
    n = int(sr * decay)
    t = np.arange(n) / sr
    noise = highpass(_noise(n, seed), 3200.0, sr, order=4)
    return noise * np.exp(-t / 0.55) * 0.5


def tom(sr: int, hz: float = 160.0, decay: float = 0.26, seed: int = 6) -> np.ndarray:
    n = int(sr * decay)
    t = np.arange(n) / sr
    freq = hz * (1.0 + 0.6 * np.exp(-t / 0.05))
    body = np.sin(2.0 * np.pi * np.cumsum(freq) / sr) * np.exp(-t / (decay * 0.4))
    return body * 0.9 + _noise(n, seed) * np.exp(-t / 0.01) * 0.15


# --------------------------------------------------------------------------
# 效果
# --------------------------------------------------------------------------

def delay_line(x: np.ndarray, sr: int, time_s: float, feedback: float = 0.34,
               mix: float = 0.28) -> np.ndarray:
    """带反馈的延迟。

    y[n] = x[n] + fb * y[n-d]。直接用长系数数组喂 lfilter 会退化成
    O(n*d) 的 FIR，几十秒的音频要跑几十亿次乘法；这里按 n mod d 把信号
    分组，组内变成一阶递推，lfilter 只在短序列上跑，整体回到 O(n)。
    """
    d = int(time_s * sr)
    if d < 2:
        return x
    wet = np.empty_like(x)
    for residue in range(d):
        segment = x[residue::d]
        wet[residue::d] = lfilter([1.0], [1.0, -feedback], segment)
    return (1.0 - mix) * x + mix * wet


def make_ir(sr: int, dur: float = 2.0, decay: float = 3.0, seed: int = 0) -> np.ndarray:
    """合成一段指数衰减的脉冲响应。"""
    n = int(sr * dur)
    t = np.arange(n) / sr
    ir = _noise(n, seed) * np.exp(-t / (dur / decay) * 2.2)
    ir[:int(sr * 0.012)] *= 0.4
    ir /= np.sqrt(np.sum(ir ** 2)) + 1e-9
    return ir


def reverb(x: np.ndarray, sr: int, dur: float = 2.0, decay: float = 3.0,
           mix: float = 0.25, seed: int = 0) -> np.ndarray:
    ir = make_ir(sr, dur, decay, seed)
    wet = fftconvolve(x, ir)[:len(x)]
    return (1.0 - mix) * x + mix * wet * 1.6


def sidechain(n: int, sr: int, kick_times: list[float], depth: float = 0.55,
              decay: float = 0.19) -> np.ndarray:
    """由底鼓触发侧链泵感的包络（0..1，1 = 未被压低）。"""
    env = np.zeros(n)
    length = int(decay * sr)
    curve = np.exp(-np.arange(length) / sr / (decay * 0.35))
    for t in kick_times:
        i = int(t * sr)
        end = min(n, i + length)
        if end > i:
            env[i:end] = np.maximum(env[i:end], curve[:end - i])
    return 1.0 - depth * env


def riser(sr: int, dur: float, seed: int = 0, f0: float = 300.0,
          f1: float = 9000.0) -> np.ndarray:
    """反向噪声上扫（build up 段用）。"""
    n = int(sr * dur)
    t = np.arange(n) / sr
    noise = _noise(n, seed)
    curve = np.linspace(f0, f1, n) ** 1.4
    sig = tv_lowpass(noise, curve, sr)
    env = np.linspace(0.05, 1.0, n) ** 2.0
    return sig * env * 0.6


# --------------------------------------------------------------------------
# 音序器
# --------------------------------------------------------------------------

def pattern_hits(pattern: str) -> list[tuple[int, float]]:
    """把 'x...X...' 解析成 [(步, 力度)]。"""
    out = []
    for index, char in enumerate(pattern):
        if char in 'xXoO':
            if char == 'X':
                vel = 1.0
            elif char == 'o':
                vel = 0.62
            elif char == 'O':
                vel = 0.9
            else:
                vel = 0.82
            out.append((index, vel))
    return out


def render_drums(buf: np.ndarray, sr: int, t0: float, step_s: float,
                  patterns: dict[str, str], seed: int = 0,
                  fill: bool = False) -> list[float]:
    """渲染一小节的鼓组，返回底鼓时间点（侧链要用）。"""
    kicks = []
    for name, pattern in patterns.items():
        if name == 'kick':
            for step, vel in pattern_hits(pattern):
                start = t0 + step * step_s
                mix_into(buf, int(start * sr), kick(sr, seed=seed + step) * vel, 0.0)
                kicks.append(start)
        elif name == 'snare':
            for step, vel in pattern_hits(pattern):
                start = t0 + step * step_s
                mix_into(buf, int(start * sr), snare(sr, seed=seed + step) * vel * 0.85, 0.02)
        elif name == 'clap':
            for step, vel in pattern_hits(pattern):
                start = t0 + step * step_s
                mix_into(buf, int(start * sr), clap(sr, seed=seed + step) * vel * 0.8, -0.04)
        elif name == 'hat':
            for step, vel in pattern_hits(pattern):
                start = t0 + step * step_s
                mix_into(buf, int(start * sr), hat(sr, False, seed + step) * vel, 0.18)
        elif name == 'open':
            for step, vel in pattern_hits(pattern):
                start = t0 + step * step_s
                mix_into(buf, int(start * sr), hat(sr, True, seed + step) * vel, -0.2)
        elif name == 'ride':
            for step, vel in pattern_hits(pattern):
                start = t0 + step * step_s
                mix_into(buf, int(start * sr), ride(sr, seed + step) * vel * 0.5, -0.3)
        elif name == 'crash':
            for step, vel in pattern_hits(pattern):
                start = t0 + step * step_s
                mix_into(buf, int(start * sr), crash(sr, seed + step) * vel, 0.0)
        elif name == 'tom':
            for step, vel in pattern_hits(pattern):
                start = t0 + step * step_s
                mix_into(buf, int(start * sr),
                         tom(sr, 150.0 + step * 8.0, seed=seed + step) * vel, 0.12)
    if fill:
        for offset in (10, 12, 13, 14, 15):
            start = t0 + offset * step_s
            mix_into(buf, int(start * sr),
                     snare(sr, decay=0.12, seed=seed + offset) * 0.5, 0.05)
    return kicks


def render_song(song: dict, sr: int = SR) -> np.ndarray:
    """把一首曲子的谱面渲染成立体声波形。"""
    bpm = song['bpm']
    beats_per_bar = song.get('beats_per_bar', 4)
    spb = 60.0 / bpm
    step_s = spb / 4.0
    bar_s = spb * beats_per_bar

    bars = []
    for section in song['sections']:
        chord_names = section.get('chords') or []
        for index in range(section['bars']):
            bars.append({
                'section': section['name'],
                'section_index': index,
                'layers': set(section.get('layers', ())),
                'drums': section.get('drums', 'none'),
                'chord': chord_names[index % len(chord_names)] if chord_names else section.get('chord'),
                'fill': section.get('fill', False),
            })

    total = int(len(bars) * bar_s * sr) + int(4 * sr)
    buses = {name: np.zeros((2, total)) for name in
             ('drums', 'bass', 'pad', 'arp', 'stab', 'lead', 'fx')}

    kick_times: list[float] = []
    lead_events = song.get('lead', {})
    arp_pattern = song.get('arp_pattern', [0, 1, 2, 3, 2, 1])
    bass_pattern = song.get('bass_pattern', [])

    for bar_index, bar in enumerate(bars):
        t0 = bar_index * bar_s
        chord = song['chords'][bar['chord']]
        layers = bar['layers']

        # --- 鼓组 ---
        if 'drums' in layers and bar['drums'] != 'none':
            style = bar['drums']
            patterns = song['drum_patterns'].get(style, {})
            kicks = render_drums(buses['drums'], sr, t0, step_s, patterns,
                                 seed=bar_index * 7 + 3, fill=bar['fill'])
            kick_times.extend(kicks)

        # --- 贝斯 ---
        if 'bass' in layers:
            for step, offset, dur_steps, vel in bass_pattern:
                start = t0 + step * step_s
                dur = dur_steps * step_s
                midi = chord['bass'] + offset
                render_note(buses['bass'], sr, int(start * sr), midi, dur,
                            shape=song.get('bass_shape', 'saw'), harmonics=14,
                            gain=0.30 * vel, pan=0.0, attack=0.006,
                            decay=0.09, sustain=0.72, release=0.05,
                            unison=2, detune_cents=9.0,
                            cutoff=song.get('bass_cutoff', 900.0),
                            seed=bar_index * 31 + step)

        # --- 铺底和弦（超锯波） ---
        if 'pad' in layers:
            for offset in chord['notes']:
                midi = chord['pad'] + offset
                render_note(buses['pad'], sr, int(t0 * sr), midi, bar_s * 0.98,
                            shape=song.get('pad_shape', 'saw'), harmonics=10,
                            gain=0.075, pan=0.0, attack=song.get('pad_attack', 0.25),
                            decay=0.2, sustain=0.8, release=0.4,
                            unison=5, detune_cents=16.0,
                            cutoff=song.get('pad_cutoff', 1500.0),
                            seed=bar_index * 13 + offset)

        # --- 16 分琶音 ---
        if 'arp' in layers:
            arp_pitches = [chord['arp'] + o for o in chord['notes']]
            arp_pitches += [chord['arp'] + 12 + o for o in chord['notes']]
            for step in range(16):
                index = arp_pattern[step % len(arp_pattern)] % len(arp_pitches)
                midi = arp_pitches[index]
                start = t0 + step * step_s
                render_note(buses['arp'], sr, int(start * sr), midi, step_s * 1.6,
                            shape=song.get('arp_shape', 'square'), harmonics=9,
                            gain=0.055, pan=0.0, attack=0.002,
                            decay=0.055, sustain=0.18, release=0.05,
                            unison=2, detune_cents=12.0,
                            cutoff=song.get('arp_cutoff', 3200.0),
                            seed=bar_index * 17 + step)

        # --- 和弦 stab ---
        if 'stab' in layers:
            for step in song.get('stab_steps', (6, 14)):
                start = t0 + step * step_s
                for offset in chord['notes']:
                    render_note(buses['stab'], sr, int(start * sr),
                                chord['pad'] + offset, step_s * 1.4,
                                shape='saw', harmonics=8, gain=0.055, pan=0.0,
                                attack=0.003, decay=0.05, sustain=0.25, release=0.08,
                                unison=4, detune_cents=22.0, cutoff=2600.0,
                                seed=bar_index * 23 + step + offset)

        # --- 主旋律 ---
        for bar_in, step, note, dur_steps, vel in lead_events.get(bar['section'], []):
            if bar_in != bar['section_index']:
                continue
            start = t0 + step * step_s
            midi = note_midi(note)
            previous = lead_events.get('_prev', {}).get(bar['section'], {}).get(bar_in)
            render_note(buses['lead'], sr, int(start * sr), midi, dur_steps * step_s,
                        shape=song.get('lead_shape', 'pulse'), harmonics=10,
                        gain=0.10 * vel, pan=0.0,
                        attack=0.008, decay=0.12, sustain=0.62, release=0.12,
                        unison=2, detune_cents=10.0,
                        cutoff=song.get('lead_cutoff', 4200.0),
                        seed=bar_index * 29 + step)

        # --- 上扫噪声（build up） ---
        if 'riser' in layers:
            mix_into(buses['fx'], int(t0 * sr), riser(sr, bar_s, seed=bar_index), 0.0)
        if 'crash' in layers and bar['section_index'] == 0:
            mix_into(buses['drums'], int(t0 * sr), crash(sr, seed=bar_index) * 0.8, 0.0)

    # ----------------------------------------------------------------------
    # 总线处理：侧链泵感 → 延迟 / 混响 → 合并
    # ----------------------------------------------------------------------
    pump = sidechain(total, sr, kick_times,
                     depth=song.get('sidechain', 0.5),
                     decay=song.get('sidechain_decay', 0.18))
    for name in ('bass', 'pad', 'stab', 'arp'):
        buses[name] *= pump

    delay_s = song.get('delay', 0.0)
    if delay_s > 0:
        send = buses['arp'].sum(axis=0) * 0.6 + buses['lead'].sum(axis=0) * 0.8
        wet = delay_line(send, sr, delay_s,
                         feedback=song.get('delay_feedback', 0.36),
                         mix=1.0)
        buses['arp'] += wet[None, :] * 0.5
        buses['lead'] += wet[None, :] * 0.5

    reverb_mix = song.get('reverb', 0.24)
    if reverb_mix > 0:
        for name in ('pad', 'lead', 'stab', 'arp'):
            mono = buses[name].sum(axis=0) * 0.5
            wet = reverb(mono, sr, dur=song.get('reverb_dur', 2.2),
                         decay=song.get('reverb_decay', 3.2), mix=1.0,
                         seed=abs(hash(name)) % 1000)
            buses[name] += wet[None, :] * reverb_mix

    master = np.zeros((2, total))
    gains = song.get('gains', {})
    for name, buf in buses.items():
        gain = gains.get(name, 1.0)
        master += buf * gain

    master = soft_clip(master, song.get('drive', 1.08))
    peak = float(np.max(np.abs(master)))
    if peak > 0:
        master *= 0.92 / peak
    return master


# --------------------------------------------------------------------------
# 曲库
# --------------------------------------------------------------------------

def _chord(bass: str, offsets: list[int], pad_octave: int = 2,
           arp_octave: int = 2) -> dict:
    bass_midi = note_midi(bass)
    return {
        'bass': bass_midi,
        'notes': offsets,
        'pad': bass_midi + 12 * pad_octave,
        'arp': bass_midi + 12 * arp_octave,
    }


TITLE_SONG = {
    'name': 'bgm_title',
    'title': 'Dusk Circuit',
    'bpm': 96,
    'chords': {
        'Am': _chord('A1', [0, 3, 7]),
        'F': _chord('F1', [0, 4, 7]),
        'C': _chord('C2', [0, 4, 7]),
        'G': _chord('G1', [0, 4, 7]),
    },
    'bass_pattern': [(0, 0, 3, 1.0), (4, 0, 1, 0.55), (6, 0, 1, 0.8),
                     (8, 0, 2, 0.9), (12, 12, 2, 0.75), (14, 7, 1, 0.6)],
    'arp_pattern': [0, 1, 2, 3, 4, 3, 2, 1],
    'drum_patterns': {
        'sparse': {'kick': 'X.......x.......', 'hat': '..x...x...x...x.'},
        'full': {'kick': 'X...x...X...x...', 'clap': '....X.......X...',
                 'hat': 'x.x.x.x.x.x.x.x.', 'open': '..............x.'},
    },
    'lead': {
        'chorus': [
            (0, 0, 'A4', 4, 1.0), (0, 4, 'C5', 2, 0.85), (0, 6, 'E5', 4, 0.95),
            (0, 10, 'D5', 4, 0.9),
            (1, 0, 'C5', 6, 0.95), (1, 8, 'A4', 6, 0.85),
            (2, 0, 'G4', 4, 0.9), (2, 4, 'C5', 4, 0.9), (2, 8, 'E5', 6, 1.0),
            (3, 0, 'D5', 4, 0.9), (3, 8, 'G4', 6, 0.85),
            (4, 0, 'A4', 6, 1.0), (4, 8, 'C5', 4, 0.9),
            (5, 0, 'A4', 4, 0.9), (5, 4, 'F4', 2, 0.8), (5, 6, 'G4', 2, 0.8),
            (5, 8, 'A4', 6, 0.9),
            (6, 0, 'G4', 4, 0.9), (6, 4, 'C5', 4, 0.9), (6, 8, 'E5', 6, 0.95),
            (7, 0, 'D5', 6, 0.9), (7, 8, 'B4', 6, 0.85),
        ],
        'chorus2': [
            (0, 0, 'A4', 4, 1.0), (0, 4, 'C5', 2, 0.85), (0, 6, 'E5', 4, 0.95),
            (0, 10, 'D5', 4, 0.9),
            (1, 0, 'C5', 6, 0.95), (1, 8, 'A4', 6, 0.85),
            (2, 0, 'G4', 4, 0.9), (2, 4, 'C5', 4, 0.9), (2, 8, 'E5', 6, 1.0),
            (3, 0, 'D5', 4, 0.9), (3, 8, 'G4', 6, 0.85),
            (4, 0, 'A4', 6, 1.0), (4, 8, 'C5', 4, 0.9),
            (5, 0, 'C5', 4, 0.9), (5, 4, 'E5', 2, 0.85), (5, 6, 'F5', 2, 0.85),
            (5, 8, 'E5', 6, 0.95),
            (6, 0, 'D5', 4, 0.9), (6, 4, 'G4', 4, 0.85), (6, 8, 'B4', 6, 0.9),
            (7, 0, 'C5', 6, 0.95), (7, 8, 'A4', 6, 0.85),
        ],
    },
    'sections': [
        {'name': 'intro', 'bars': 6, 'layers': ('pad', 'arp'), 'drums': 'none',
         'chords': ['Am', 'Am', 'F', 'F', 'C', 'C']},
        {'name': 'verse', 'bars': 8, 'layers': ('pad', 'arp', 'bass'),
         'drums': 'sparse', 'chords': ['Am', 'F', 'C', 'G', 'Am', 'F', 'C', 'G']},
        {'name': 'chorus', 'bars': 8,
         'layers': ('pad', 'arp', 'bass', 'lead', 'drums'), 'drums': 'full',
         'chords': ['Am', 'F', 'C', 'G', 'Am', 'F', 'C', 'G']},
        {'name': 'break', 'bars': 6, 'layers': ('pad', 'arp', 'lead'),
         'drums': 'none', 'chords': ['Am', 'Am', 'F', 'F', 'C', 'G']},
        {'name': 'chorus2', 'bars': 6,
         'layers': ('pad', 'arp', 'bass', 'lead', 'drums'), 'drums': 'full',
         'chords': ['Am', 'F', 'C', 'G', 'Am', 'F']},
        {'name': 'outro', 'bars': 4, 'layers': ('pad', 'arp'), 'drums': 'none',
         'chords': ['Am', 'F', 'C', 'G']},
    ],
    'arp_shape': 'square',
    'lead_shape': 'pulse',
    'pad_cutoff': 1500.0,
    'arp_cutoff': 3400.0,
    'delay': 0.375,
    'delay_feedback': 0.34,
    'reverb': 0.26,
    'reverb_dur': 2.4,
    'sidechain': 0.22,
    'drive': 1.05,
    'gains': {'drums': 0.9, 'bass': 1.0, 'pad': 1.0, 'arp': 0.9, 'lead': 1.0},
}


COMBAT_SONG = {
    'name': 'bgm_combat',
    'title': 'Sandstorm Pulse',
    'bpm': 140,
    'chords': {
        'Dm': _chord('D2', [0, 3, 7, 10]),
        'Bb': _chord('Bb1', [0, 4, 7, 10]),
        'F': _chord('F2', [0, 4, 7, 11]),
        'C': _chord('C2', [0, 4, 7, 10]),
    },
    'bass_pattern': [(0, 0, 1, 1.0), (2, 0, 1, 0.55), (3, 0, 1, 0.55),
                     (4, 0, 1, 0.95), (6, 0, 1, 0.55), (7, 0, 1, 0.55),
                     (8, 12, 1, 0.9), (10, 0, 1, 0.55), (11, 0, 1, 0.55),
                     (12, 0, 1, 0.9), (14, 7, 1, 0.6), (15, 0, 1, 0.55)],
    'arp_pattern': [0, 1, 2, 3, 4, 5, 6, 7, 6, 5, 4, 3, 2, 1, 0, 1],
    'drum_patterns': {
        'build': {'kick': 'X...x...X...x...', 'clap': '....X.......X...',
                  'hat': 'x.x.x.x.x.x.x.x.', 'open': '..............o.'},
        'full': {'kick': 'X...x...X...x...', 'clap': '....X.......X...',
                 'hat': 'xoxoxoxoxoxoxoxo', 'open': '..............o.',
                 'ride': '..o...o...o...o.'},
        'break': {'hat': '................', 'open': '..............o.'},
    },
    'stab_steps': (6, 14),
    'lead': {
        'main2': [
            (0, 0, 'D5', 2, 1.0), (0, 2, 'F5', 2, 0.9), (0, 4, 'A5', 4, 1.0),
            (0, 8, 'G5', 2, 0.9), (0, 10, 'F5', 2, 0.85), (0, 12, 'D5', 4, 0.95),
            (1, 0, 'C5', 4, 0.95), (1, 4, 'D5', 4, 0.95), (1, 8, 'F5', 6, 1.0),
            (2, 0, 'E5', 4, 0.95), (2, 4, 'G5', 4, 0.95), (2, 8, 'A5', 4, 1.0),
            (2, 12, 'G5', 2, 0.9), (3, 0, 'F5', 8, 0.95),
        ],
    },
    'sections': [
        {'name': 'intro', 'bars': 4, 'layers': ('pad', 'arp'), 'drums': 'none',
         'chords': ['Dm', 'Bb', 'F', 'C']},
        {'name': 'build', 'bars': 4, 'layers': ('pad', 'arp', 'bass', 'riser'),
         'drums': 'build', 'chords': ['Dm', 'Bb', 'F', 'C']},
        {'name': 'main', 'bars': 16,
         'layers': ('pad', 'arp', 'bass', 'stab', 'drums'), 'drums': 'full',
         'chords': ['Dm', 'Bb', 'F', 'C'] * 4},
        {'name': 'break', 'bars': 4, 'layers': ('pad', 'arp', 'stab'), 'drums': 'break',
         'chords': ['Dm', 'Bb', 'F', 'C']},
        {'name': 'build2', 'bars': 4,
         'layers': ('pad', 'arp', 'bass', 'stab', 'drums', 'riser'), 'drums': 'build',
         'chords': ['Dm', 'Bb', 'F', 'C']},
        {'name': 'main2', 'bars': 16,
         'layers': ('pad', 'arp', 'bass', 'stab', 'lead', 'drums'), 'drums': 'full',
         'chords': ['Dm', 'Bb', 'F', 'C'] * 4},
        {'name': 'outro', 'bars': 4, 'layers': ('pad', 'arp'), 'drums': 'none',
         'chords': ['Dm', 'Bb', 'F', 'C']},
    ],
    'arp_shape': 'square',
    'lead_shape': 'saw',
    'pad_cutoff': 1900.0,
    'arp_cutoff': 4200.0,
    'bass_cutoff': 1100.0,
    'delay': 0.214,
    'delay_feedback': 0.38,
    'reverb': 0.2,
    'reverb_dur': 1.8,
    'sidechain': 0.52,
    'sidechain_decay': 0.17,
    'drive': 1.12,
    'gains': {'drums': 1.0, 'bass': 1.05, 'pad': 0.85, 'arp': 0.95,
              'stab': 0.9, 'lead': 1.0},
}


BOSS_SONG = {
    'name': 'bgm_boss',
    'title': 'Overseer Protocol',
    'bpm': 158,
    'chords': {
        'Em': _chord('E1', [0, 3, 7, 10]),
        'C': _chord('C2', [0, 4, 7, 10]),
        'D': _chord('D2', [0, 4, 7, 9]),
    },
    'bass_pattern': [(0, 0, 1, 1.0), (2, 0, 1, 0.45), (3, 0, 1, 0.45),
                     (4, 0, 1, 0.95), (6, 0, 1, 0.45), (7, 0, 1, 0.45),
                     (8, 12, 1, 0.9), (10, 0, 1, 0.45), (11, 0, 1, 0.45),
                     (12, 0, 1, 0.95), (14, 3, 1, 0.5), (15, 0, 1, 0.5)],
    'arp_pattern': [0, 2, 4, 6, 7, 6, 4, 2, 0, 2, 4, 6, 7, 6, 4, 2],
    'drum_patterns': {
        'dark': {'kick': 'X...............', 'ride': 'o.o.o.o.o.o.o.o.'},
        'build': {'kick': 'X...x...X...x...', 'clap': '....X.......X...',
                  'hat': 'xoxoxoxoxoxoxoxo', 'open': '..............o.',
                  'tom': '............o.o.'},
        'full': {'kick': 'X...x...X...x...', 'clap': '....X.......X...',
                 'hat': 'xoxoxoxoxoxoxoxo', 'open': '..............o.',
                 'ride': '..o...o...o...o.'},
    },
    'stab_steps': (6, 14),
    'lead': {
        'main2': [
            (0, 0, 'B4', 2, 1.0), (0, 2, 'E5', 2, 0.95), (0, 4, 'G5', 4, 1.0),
            (0, 8, 'F#5', 2, 0.9), (0, 10, 'E5', 2, 0.85), (0, 12, 'B4', 4, 0.95),
            (1, 0, 'A4', 4, 0.95), (1, 4, 'C5', 4, 0.9), (1, 8, 'E5', 6, 1.0),
            (2, 0, 'D5', 2, 1.0), (2, 2, 'A5', 2, 0.95), (2, 4, 'F#5', 4, 1.0),
            (2, 8, 'E5', 4, 0.95), (3, 0, 'D5', 8, 1.0),
            (4, 0, 'B4', 2, 1.0), (4, 2, 'E5', 2, 0.95), (4, 4, 'G5', 4, 1.0),
            (4, 8, 'A5', 2, 0.9), (4, 10, 'G5', 2, 0.85), (4, 12, 'E5', 4, 0.95),
            (5, 0, 'F#5', 6, 0.95), (5, 8, 'E5', 4, 0.9),
            (6, 0, 'D5', 2, 1.0), (6, 2, 'A5', 2, 0.95), (6, 4, 'F#5', 4, 1.0),
            (6, 8, 'E5', 4, 0.95), (7, 0, 'B4', 8, 1.0),
        ],
    },
    'sections': [
        {'name': 'intro', 'bars': 6, 'layers': ('pad',), 'drums': 'dark',
         'chords': ['Em', 'Em', 'C', 'D', 'Em', 'Em']},
        {'name': 'build', 'bars': 4, 'layers': ('pad', 'arp', 'bass', 'riser'),
         'drums': 'build', 'chords': ['Em', 'C', 'D', 'Em']},
        {'name': 'main', 'bars': 16,
         'layers': ('pad', 'arp', 'bass', 'stab', 'drums'), 'drums': 'full',
         'chords': ['Em', 'C', 'D', 'Em'] * 4},
        {'name': 'break', 'bars': 4, 'layers': ('pad', 'arp', 'stab'), 'drums': 'none',
         'chords': ['Em', 'C', 'D', 'Em']},
        {'name': 'build2', 'bars': 4,
         'layers': ('pad', 'arp', 'bass', 'stab', 'drums', 'riser'), 'drums': 'build',
         'chords': ['Em', 'C', 'D', 'Em']},
        {'name': 'main2', 'bars': 16,
         'layers': ('pad', 'arp', 'bass', 'stab', 'lead', 'drums'), 'drums': 'full',
         'chords': ['Em', 'C', 'D', 'Em'] * 4},
        {'name': 'outro', 'bars': 6, 'layers': ('pad', 'arp'), 'drums': 'none',
         'chords': ['Em', 'Em', 'C', 'D', 'Em', 'Em']},
    ],
    'arp_shape': 'pulse',
    'lead_shape': 'saw',
    'bass_shape': 'square',
    'pad_cutoff': 1400.0,
    'arp_cutoff': 3600.0,
    'bass_cutoff': 1400.0,
    'delay': 0.238,
    'delay_feedback': 0.42,
    'reverb': 0.24,
    'reverb_dur': 2.6,
    'sidechain': 0.58,
    'sidechain_decay': 0.16,
    'drive': 1.25,
    'gains': {'drums': 1.05, 'bass': 1.0, 'pad': 0.8, 'arp': 0.85,
              'stab': 0.85, 'lead': 1.0},
}


RESULT_SONG = {
    'name': 'bgm_result',
    'title': 'Ember Afterglow',
    'bpm': 88,
    'chords': {
        'F': _chord('F2', [0, 4, 7, 11]),
        'Dm': _chord('D2', [0, 3, 7, 10]),
        'Bb': _chord('Bb1', [0, 4, 7, 10]),
        'C': _chord('C2', [0, 4, 7, 10]),
    },
    'bass_pattern': [(0, 0, 6, 0.95), (8, 0, 3, 0.7), (12, 7, 3, 0.6)],
    'arp_pattern': [0, 2, 1, 3, 2, 4, 3, 5],
    'drum_patterns': {
        'soft': {'kick': 'X.......X.......', 'snare': '....x.......x...',
                 'hat': '..x...x...x...x.'},
        'sparse': {'kick': 'X...............', 'hat': '....x.......x...'},
    },
    'lead': {
        'B': [
            (0, 0, 'F4', 4, 0.9), (0, 6, 'A4', 2, 0.8), (0, 8, 'C5', 6, 0.9),
            (1, 0, 'D5', 8, 0.85), (2, 0, 'C5', 4, 0.85), (2, 6, 'A4', 4, 0.8),
            (3, 0, 'F4', 12, 0.85),
        ],
    },
    'sections': [
        {'name': 'intro', 'bars': 4, 'layers': ('pad',), 'drums': 'none',
         'chords': ['F', 'Dm', 'Bb', 'C']},
        {'name': 'A', 'bars': 12, 'layers': ('pad', 'arp', 'bass', 'drums'),
         'drums': 'soft', 'chords': ['F', 'Dm', 'Bb', 'C'] * 3},
        {'name': 'B', 'bars': 8,
         'layers': ('pad', 'arp', 'bass', 'lead', 'drums'), 'drums': 'soft',
         'chords': ['Bb', 'C', 'F', 'Dm', 'Bb', 'C', 'F', 'F']},
        {'name': 'outro', 'bars': 8, 'layers': ('pad', 'arp', 'bass'),
         'drums': 'sparse', 'chords': ['F', 'Dm', 'Bb', 'C', 'F', 'F', 'Bb', 'C']},
    ],
    'arp_shape': 'tri',
    'lead_shape': 'tri',
    'pad_shape': 'tri',
    'pad_attack': 0.5,
    'pad_cutoff': 1200.0,
    'arp_cutoff': 2600.0,
    'bass_cutoff': 700.0,
    'delay': 0.409,
    'delay_feedback': 0.28,
    'reverb': 0.34,
    'reverb_dur': 3.0,
    'sidechain': 0.14,
    'drive': 1.02,
    'gains': {'drums': 0.55, 'bass': 0.85, 'pad': 1.05, 'arp': 0.8, 'lead': 0.85},
}


SONGS = [TITLE_SONG, COMBAT_SONG, BOSS_SONG, RESULT_SONG]


# --------------------------------------------------------------------------
# 输出
# --------------------------------------------------------------------------

def encode_mp3(samples: np.ndarray, path: str, sr: int = SR,
               bitrate: int = 112) -> int:
    """把立体声波形编码成 MP3，返回字节数。

    `bitrate` 的单位是 kbps：lameenc 的 set_bit_rate 直接透传给
    lame_set_brate，而后者要的是 kbps，传比特数会被钳到 320 kbps 上限。
    set_quality 会覆盖码率，所以必须放在 set_bit_rate 之前调用。
    """
    import lameenc

    clipped = np.clip(samples.T, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype('<i2')
    encoder = lameenc.Encoder()
    encoder.set_in_sample_rate(sr)
    encoder.set_channels(2)
    encoder.set_quality(2)
    encoder.set_bit_rate(int(bitrate))
    data = encoder.encode(pcm.tobytes())
    data += encoder.flush()
    with open(path, 'wb') as handle:
        handle.write(data)
    return len(data)


def write_wav(samples: np.ndarray, path: str, sr: int = SR) -> None:
    from scipy.io import wavfile
    pcm = (np.clip(samples.T, -1.0, 1.0) * 32767.0).astype('<i2')
    wavfile.write(path, sr, pcm)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='生成 90 年代电子音游戏 BGM')
    parser.add_argument('--out', default='assets/audio', help='MP3 输出目录')
    parser.add_argument('--stems', default='', help='可选：同时输出 WAV 母带目录')
    parser.add_argument('--bitrate', type=int, default=112, help='MP3 码率（kbps）')
    parser.add_argument('--only', default='', help='只生成指定曲子（逗号分隔）')
    args = parser.parse_args(argv)

    os.makedirs(args.out, exist_ok=True)
    if args.stems:
        os.makedirs(args.stems, exist_ok=True)

    wanted = {name.strip() for name in args.only.split(',') if name.strip()}
    for song in SONGS:
        if wanted and song['name'] not in wanted:
            continue
        print(f"→ {song['name']} / {song['title']} ({song['bpm']} BPM) ...",
              flush=True)
        audio = render_song(song)
        if args.stems:
            write_wav(audio, os.path.join(args.stems, song['name'] + '.wav'))
        path = os.path.join(args.out, song['name'] + '.mp3')
        size = encode_mp3(audio, path, bitrate=args.bitrate)
        seconds = audio.shape[1] / SR
        peak = float(np.max(np.abs(audio)))
        rms = float(np.sqrt(np.mean(audio ** 2)))
        print(f"  {path}  {seconds:6.1f}s  {size / 1024:7.1f} KB  "
              f"peak {peak:.3f}  rms {rms:.4f} ({20 * np.log10(rms + 1e-9):.1f} dBFS)")
    return 0


if __name__ == '__main__':
    sys.exit(main())
