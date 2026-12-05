"""The video's own music and sound effects, synthesised from scratch (no samples, no AI): licence-clean by construction.

    python tools/make_audio.py [OUT_DIR=audio]

Writes 48 kHz WAV files and sources-catalog.json in the engine's catalog format (id, media_kind, path, sha256, licence,
ai_generated: false). The music is longer than any short, so the finish never has to loop it.
"""
import hashlib
import json
import os
import sys

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt

SR = 48000
OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), '..', 'audio'))
rng = np.random.default_rng(20261205)


def t_of(sec):
    return np.arange(int(sec * SR)) / SR


def env(n, a=0.002, d=0.2, curve=6.0):
    """attack then exponential decay over n samples"""
    t = np.arange(n) / SR
    e = np.minimum(1.0, t / max(a, 1e-4)) * np.exp(-curve * np.maximum(0, t - a) / max(d, 1e-3))
    return e


def bp(x, lo, hi, order=2):
    return sosfilt(butter(order, [lo, hi], btype='band', fs=SR, output='sos'), x)


def lp(x, f, order=2):
    return sosfilt(butter(order, f, btype='low', fs=SR, output='sos'), x)


def hp(x, f, order=2):
    return sosfilt(butter(order, f, btype='high', fs=SR, output='sos'), x)


def note_hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def add(buf, x, at):
    i = int(at * SR)
    if i >= len(buf):
        return
    n = min(len(x), len(buf) - i)
    buf[i:i + n] += x[:n]


# ---------------------------------------------------------------- music: a bouncy loop in C, 120 bpm, 150 s

def kick():
    t = t_of(0.32)
    f = 45 + 75 * np.exp(-t * 28)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(len(t), 0.001, 0.22, 5)


def clap():
    n = int(0.16 * SR)
    x = bp(rng.standard_normal(n), 900, 4200) * env(n, 0.001, 0.09, 6)
    return x * 0.8


def hat(open_=False):
    n = int((0.12 if open_ else 0.035) * SR)
    return hp(rng.standard_normal(n), 7000) * env(n, 0.0005, 0.05 if open_ else 0.015, 5) * 0.35


def pluck(m, dur=0.22, bright=1.0):
    t = t_of(dur)
    f = note_hz(m)
    x = np.sin(2 * np.pi * f * t) + 0.35 * bright * np.sin(2 * np.pi * 2 * f * t) + 0.12 * bright * np.sin(2 * np.pi * 3 * f * t)
    return x * env(len(t), 0.002, dur * 0.55, 5)


def bass(m, dur):
    t = t_of(dur)
    f = note_hz(m)
    x = sum(np.sin(2 * np.pi * k * f * t) / k for k in (1, 3, 5, 7))
    return lp(x, 900) * env(len(t), 0.004, dur * 0.9, 2.5)


def pad(ms, dur):
    t = t_of(dur)
    x = np.zeros_like(t)
    for m in ms:
        for det in (-0.08, 0.08):
            f = note_hz(m + det)
            x += 2 * (t * f - np.floor(0.5 + t * f))  # saw
    x = lp(x, 1600) / (2 * len(ms))
    a = np.minimum(1, t / 0.35) * np.minimum(1, (dur - t) / 0.3)
    return x * np.clip(a, 0, 1)


def bell(m, dur=0.9):
    t = t_of(dur)
    f = note_hz(m)
    x = np.sin(2 * np.pi * f * t) + 0.4 * np.sin(2 * np.pi * 2.76 * f * t) * np.exp(-t * 6) + 0.2 * np.sin(2 * np.pi * 5.4 * f * t) * np.exp(-t * 10)
    return x * env(len(t), 0.002, dur * 0.6, 4)


def make_music(seconds=150.0, bpm=120):
    beat = 60 / bpm
    bar = 4 * beat
    L = np.zeros(int(seconds * SR) + SR)
    R = np.zeros_like(L)
    # C - G - Am - F, then C - Em - F - G
    prog = [(48, [60, 64, 67]), (43, [59, 62, 67]), (45, [60, 64, 69]), (41, [60, 65, 69]),
            (48, [60, 64, 67]), (40, [59, 64, 67]), (41, [60, 65, 69]), (43, [59, 62, 67])]
    motif = [72, 74, 76, 79, 76, 74, 72, None, 74, 76, 77, 76, 74, 72, 71, None]
    nbars = int(seconds / bar)
    for b in range(nbars):
        t0 = b * bar
        root, chord = prog[b % len(prog)]
        intro = b < 2
        # pad on every bar, quiet
        p = pad(chord, bar) * 0.16
        add(L, p, t0); add(R, p, t0)
        # bass: root, root, octave, root on eighths with rests
        if not intro:
            for k, (off, mm) in enumerate([(0, 0), (1, 0), (2, 12), (3, 0), (4, 0), (5, 7), (6, 12), (7, 0)]):
                x = bass(root + mm, beat * 0.45) * 0.34
                add(L, x, t0 + off * beat / 2); add(R, x, t0 + off * beat / 2)
        # drums
        for q in range(4):
            tq = t0 + q * beat
            if not intro:
                k = kick() * 0.62
                add(L, k, tq); add(R, k, tq)
                if q in (1, 3):
                    c = clap() * 0.36
                    add(L, c * 0.9, tq); add(R, c, tq)
            for e in range(2):
                h = hat(open_=(e == 1 and q == 3)) * (0.55 if e == 0 else 0.4)
                add(L, h * 0.7, tq + e * beat / 2); add(R, h, tq + e * beat / 2)
        # plucked arpeggio on sixteenths, panned a little left
        arp = [chord[0], chord[1], chord[2], chord[1] + 12, chord[2], chord[1], chord[0] + 12, chord[2]]
        for s in range(16):
            if s % 4 == 3 and b % 2 == 1:
                continue
            x = pluck(arp[s % len(arp)], 0.2, 0.8) * 0.12
            add(L, x * 1.0, t0 + s * beat / 4); add(R, x * 0.6, t0 + s * beat / 4)
        # a bell motif every other 4-bar phrase, panned right
        if b % 8 >= 4 and not intro:
            for s in range(8):
                m = motif[(b % 4) * 4 + s // 2] if s % 2 == 0 else None
                if m is not None:
                    x = bell(m, 0.8) * 0.1
                    add(L, x * 0.6, t0 + s * beat / 2); add(R, x, t0 + s * beat / 2)
    n = int(seconds * SR)
    st = np.stack([L[:n], R[:n]], axis=1)
    st = hp(st.T, 30).T
    fade = int(2.0 * SR)
    st[-fade:] *= np.linspace(1, 0, fade)[:, None]
    return st / np.max(np.abs(st)) * 0.89


# ---------------------------------------------------------------- effects

def sweep_noise(dur, f0, f1, q=1.2):
    """noise through a band that slides from f0 to f1 (a state-variable filter, sample by sample)"""
    n = int(dur * SR)
    x = rng.standard_normal(n)
    y = np.zeros(n)
    low = band = 0.0
    fs = np.geomspace(f0, f1, n)
    damp = 1 / q
    for i in range(n):
        f = 2 * np.sin(np.pi * fs[i] / SR)
        high = x[i] - low - damp * band
        band += f * high
        low += f * band
        y[i] = band
    return y


def fx_whoosh():
    d = 0.5
    x = sweep_noise(d, 300, 5000, 1.6)
    t = t_of(d)
    e = np.sin(np.pi * np.clip(t / d, 0, 1)) ** 1.5
    return x * e


def fx_boom():
    t = t_of(1.4)
    f = 32 + 70 * np.exp(-t * 7)
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 3.2)
    nz = lp(rng.standard_normal(len(t)), 500) * np.exp(-t * 9) * 0.8
    return s + nz


def fx_pop():
    t = t_of(0.13)
    f = 380 + 700 * np.exp(-t * 40)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(len(t), 0.001, 0.05, 4)


def fx_ding():
    t = t_of(1.3)
    f = 1318.5
    x = np.sin(2 * np.pi * f * t) + 0.5 * np.sin(2 * np.pi * 2.0 * f * t) * np.exp(-t * 4) + 0.25 * np.sin(2 * np.pi * 3.01 * f * t) * np.exp(-t * 7)
    return x * env(len(t), 0.001, 0.9, 4)


def fx_sparkle():
    out = np.zeros(int(1.0 * SR))
    for k in range(16):
        at = 0.04 + k * 0.05 + rng.uniform(-0.015, 0.015)
        t = t_of(0.16)
        f = rng.uniform(2500, 6500)
        add(out, np.sin(2 * np.pi * f * t) * env(len(t), 0.001, 0.06, 4) * (0.5 + 0.5 * k / 15), at)
    return out


def fx_riser():
    d = 1.6
    t = t_of(d)
    nz = sweep_noise(d, 400, 7000, 2.0) * (t / d) ** 2
    f = 180 * (8 ** (t / d))
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * (t / d) ** 2 * 0.5
    return nz + s


def fx_glitch():
    out = np.zeros(int(0.55 * SR))
    at = 0.0
    while at < 0.5:
        d = rng.uniform(0.018, 0.045)
        if rng.uniform() < 0.75:
            t = t_of(d)
            f = rng.uniform(120, 2200)
            add(out, np.sign(np.sin(2 * np.pi * f * t)) * 0.6 * rng.uniform(0.4, 1.0), at)
        at += d
    return lp(out, 6000)


def fx_knock():
    out = np.zeros(int(0.6 * SR))
    for at in (0.0, 0.17):
        t = t_of(0.2)
        x = np.sin(2 * np.pi * 170 * t) * np.exp(-t * 30) + lp(rng.standard_normal(len(t)), 1800) * np.exp(-t * 45) * 0.7
        add(out, x, at)
    return out


EFFECTS = {'whoosh': fx_whoosh, 'boom': fx_boom, 'pop': fx_pop, 'ding': fx_ding, 'sparkle': fx_sparkle,
           'riser': fx_riser, 'glitch': fx_glitch, 'knock': fx_knock}


def write(rel, data):
    p = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    sf.write(p, data.astype(np.float32), SR, subtype='PCM_24')
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def main():
    lic = 'own work: synthesised from scratch by tools/make_audio.py (no samples, no AI), CC0-1.0'
    assets = []
    sha = write('music/own-loop.wav', make_music())
    assets.append({'id': 'own-loop', 'media_kind': 'music', 'path': 'music/own-loop.wav', 'sha256': sha, 'license': lic, 'ai_generated': False,
                   'notes': 'C major, 120 bpm, 150 s: pad, bass, kick, clap, hats, plucked arpeggio, bell motif'})
    for name, fn in EFFECTS.items():
        x = fn()
        x = x / np.max(np.abs(x)) * 0.9
        sha = write(f'sfx/{name}.wav', x)
        assets.append({'id': f'own-{name}', 'media_kind': 'sfx', 'path': f'sfx/{name}.wav', 'sha256': sha, 'license': lic, 'ai_generated': False})
    with open(os.path.join(OUT, 'sources-catalog.json'), 'w') as f:
        json.dump({'assets': assets}, f, indent=1)
    print(f'{OUT}: music + {len(EFFECTS)} effects')


if __name__ == '__main__':
    main()
