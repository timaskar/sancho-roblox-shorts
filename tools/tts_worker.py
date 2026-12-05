"""A local voice for the engine: one process that keeps a text-to-speech model and a forced aligner loaded and answers
one JSON line per request on stdin (tools/voice.mjs is its client).

    {"cmd": "load", "repo": "...", "voice": "...", "kw": {...}}          -> {"ok": true, "load_s": ...}
    {"cmd": "say", "text": "...", "out": "/path/take.wav", "attempt": 0} -> {"ok": true, "words": [...], "checks": {...}}

A take is written as 48 kHz mono WAV. Its words are timed by Qwen3-ForcedAligner against the text that was read, and the
take is checked the way the ear would: the words a recogniser hears (whisper.cpp), the last word of every sentence heard
whole, no noise after the last word, no abrupt cut at the end.
"""
import json
import os
import subprocess
import sys
import tempfile
import time

import numpy as np
import soundfile as sf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from voice_bakeoff import align, ming_caption, norm, recognise, rms_db, sentences  # noqa: E402

ALIGNER = os.environ.get('SANCHO_ALIGNER', 'mlx-community/Qwen3-ForcedAligner-0.6B-8bit')
state = {}


def reply(x):
    sys.stdout.write(json.dumps(x) + '\n')
    sys.stdout.flush()


def load(cmd):
    from mlx_audio.stt import load as load_stt
    from mlx_audio.tts import load as load_tts
    t0 = time.perf_counter()
    state['tts'] = load_tts(cmd['repo'])
    state['voice'] = cmd.get('voice')
    state['kw'] = dict(cmd.get('kw', {}))
    if 'ming_speed' in state['kw']:
        # Ming-3.0: the built-in voice and the pace go together in one control caption
        state['kw']['instruct'] = ming_caption(state['voice'], state['kw'].pop('ming_speed'))
        state['voice'] = None
    state['aligner'] = load_stt(ALIGNER)
    # the first call compiles: done here, not inside the first take's time
    list(state['tts'].generate(text='Warm up.', **({'voice': state['voice']} if state['voice'] else {}), **state['kw']))
    return {'ok': True, 'load_s': round(time.perf_counter() - t0, 2)}


def say(cmd):
    text, out, attempt = cmd['text'], cmd['out'], int(cmd.get('attempt', 0))
    kw = dict(state['kw'])
    if state['voice']:
        kw['voice'] = state['voice']
    if attempt:
        # a retake must differ: another seed where the model takes one, some sampling where it is greedy
        kw['seed'] = 1000 + attempt
        if 'temperature' in kw or 'Ming' in str(state['tts'].__class__.__module__) + str(cmd.get('repo', '')):
            kw['temperature'] = min(0.2 + 0.15 * attempt, 0.7)
    t0 = time.perf_counter()
    parts, sr = [], None
    try:
        gen = state['tts'].generate(text=text, **kw)
    except TypeError:
        kw.pop('seed', None)
        gen = state['tts'].generate(text=text, **kw)
    for r in gen:
        parts.append(np.array(r.audio, dtype=np.float32).reshape(-1))
        sr = r.sample_rate
    synth_s = time.perf_counter() - t0
    x = np.concatenate(parts)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        raw = os.path.join(tmp, 'raw.wav')
        sf.write(raw, x, sr, subtype='FLOAT')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', raw, '-ar', '48000', '-ac', '1', '-c:a', 'pcm_f32le', out], check=True)
    y, _ = sf.read(out, dtype='float32')
    # words timed against the text that was read
    t1 = time.perf_counter()
    items = list(state['aligner'].generate(audio=out, text=text, language='English'))
    if items and isinstance(items[0], list):
        items = items[0]
    words_txt = text.split()
    timed = [{'word': it.text, 'start': float(it.start_time), 'end': float(it.end_time)} for it in items if norm(it.text)]
    # map the aligner's words onto the words of the text in order (it drops punctuation; it may split a hyphenated word)
    words, j = [], 0
    for w in words_txt:
        target = norm(w)
        if not target:
            words.append({'word': w, 'start': None, 'end': None})
            continue
        acc, s0, e0 = '', None, None
        while j < len(timed) and len(acc) < len(target):
            acc += norm(timed[j]['word'])
            s0 = timed[j]['start'] if s0 is None else s0
            e0 = timed[j]['end']
            j += 1
        words.append({'word': w, 'start': s0, 'end': e0})
    align_s = time.perf_counter() - t1
    # the ear: what a recogniser hears, the ends of sentences, the tail and the end of the take
    with tempfile.TemporaryDirectory() as work:
        heard = recognise(out, work)
    errors, match = align(words_txt, heard)
    _, sents = sentences(text)
    ends = [match[s['to']] is not None for s in sents]
    last_end = max((w['end'] for w in words if w['end'] is not None), default=len(y) / 48000)
    tail = y[int(min(len(y), (last_end + 0.15) * 48000)):]
    hop = int(0.05 * 48000)
    peak = max(rms_db(y[i:i + hop]) for i in range(0, max(1, len(y) - hop), hop))
    # the tone at the end of every sentence, on the last word as the aligner timed it: a statement should not go up
    # (+2 semitones or more is a clear rise), a question should not go down
    import parselmouth
    pitch = parselmouth.Sound(y.astype(np.float64), sampling_frequency=48000).to_pitch(time_step=0.01, pitch_floor=70, pitch_ceiling=450)
    f0, ft = pitch.selected_array['frequency'], pitch.xs()
    tone = []
    for s in sents:
        w = words[s['to']]
        if w['start'] is None:
            continue
        sel = (ft >= w['start']) & (ft <= w['end'] + 0.05) & (f0 > 0)
        v = 12 * np.log2(f0[sel] / 100.0)
        if len(v) >= 4:
            h = len(v) // 2
            tone.append({'word': words_txt[s['to']], 'question': s['question'], 'move_st': round(float(np.median(v[h:]) - np.median(v[:h])), 2)})
    checks = {
        'tone': tone,
        'rising_statements': [t['word'] for t in tone if not t['question'] and t['move_st'] >= 2.0],
        'falling_questions': [t['word'] for t in tone if t['question'] and t['move_st'] < 0],
        'wer': round(errors / max(1, len(words_txt)), 4),
        'endings_whole': [int(sum(ends)), len(ends)],
        'missed_endings': [words_txt[s['to']] for s, ok in zip(sents, ends) if not ok],
        'tail_db': round(rms_db(tail), 1) if len(tail) > int(0.02 * 48000) else None,
        'end_cut_db': round(rms_db(y[-int(0.015 * 48000):]) - peak, 1),
        'heard': ' '.join(w['word'] for w in heard),
    }
    return {'ok': True, 'seconds': round(len(y) / 48000, 3), 'rate': 48000, 'words': words, 'synth_s': round(synth_s, 2), 'align_s': round(align_s, 2), 'checks': checks}


def main():
    for line in sys.stdin:
        if not line.strip():
            continue
        cmd = json.loads(line)
        try:
            reply(load(cmd) if cmd['cmd'] == 'load' else say(cmd))
        except Exception as e:  # the client decides what to do with a failed request
            reply({'ok': False, 'error': f'{type(e).__name__}: {e}'})


if __name__ == '__main__':
    main()
