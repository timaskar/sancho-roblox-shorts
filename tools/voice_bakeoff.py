"""Voice bake-off: the same blocks of the script read by each candidate local model, then measured.

    python tools/voice_bakeoff.py OUT_DIR [--only id1,id2] [--list-voices repo]

For every take: synthesis time and real-time factor, the words a recogniser hears (whisper.cpp, the same flags as the
engine's own check), word error, whether the last word of every sentence is heard whole, noise after the last word, an
abrupt cut at the end of the take, the pitch movement on the last word of every sentence (a statement should fall, a
question rise), the pitch range of the take and its pace. Results go to OUT_DIR/results.json and a table on stdout; the
takes are kept as WAV and MP3 for listening.
"""
import json
import os
import re
import subprocess
import sys
import time

import numpy as np
import parselmouth
import soundfile as sf

WHISPER = os.environ.get('SANCHO_WHISPER', 'whisper-cli')
WHISPER_MODEL = os.environ['SANCHO_WHISPER_MODEL']

# four blocks of the script, as the engine cuts them (whole sentences, 14-28 words): statements, a question, quotes,
# a number written out, and the last lines of the video
BLOCKS = [
    'In this world, everyone has a level. It floats right above your head. You can\'t hide it. Ever. The higher the number, the more respect.',
    'My dad is level forty. My sister is level ninety-nine. And me? Level one. The lowest number in the whole city.',
    '"Your sign isn\'t broken," he whispered. "It\'s just too small." I had no idea what that meant.',
    'His sign flickered for one second. It didn\'t show a number. It showed infinity.',
]

MING = 'mlx-community/Ming-3.0-tts-0.5B-bf16'
ZONOS = 'mlx-community/ZONOS3-Mini'
KOKORO = 'mlx-community/Kokoro-82M-bf16'
CANDIDATES = [
    {'id': 'ming-us-james', 'repo': MING, 'voice': 'US_James', 'kw': {'lang_code': 'en'}},
    {'id': 'ming-uk-george', 'repo': MING, 'voice': 'UK_George', 'kw': {'lang_code': 'en'}},
    # the same voice with the model's own pace control (a field of Ming-3.0's control caption, not a stretch of the audio)
    {'id': 'ming-us-james-slow', 'repo': MING, 'voice': 'US_James', 'kw': {'lang_code': 'en', 'ming_speed': '慢速'}},
    {'id': 'ming-us-james-mid', 'repo': MING, 'voice': 'US_James', 'kw': {'lang_code': 'en', 'ming_speed': '中速'}},
    {'id': 'zonos-A', 'repo': ZONOS, 'voice': None, 'kw': {'lang_code': 'en', 'seed': 7}},
    {'id': 'zonos-B', 'repo': ZONOS, 'voice': None, 'kw': {'lang_code': 'en', 'seed': 7}},
    {'id': 'kokoro-am-michael', 'repo': KOKORO, 'voice': 'am_michael', 'kw': {'lang_code': 'a'}},
    {'id': 'kokoro-am-puck', 'repo': KOKORO, 'voice': 'am_puck', 'kw': {'lang_code': 'a'}},
]

NUM = {'1': 'one', '8': 'eight', '10': 'ten', '40': 'forty', '60': 'sixty', '99': 'ninetynine', '100': 'hundred'}


def norm(w):
    w = w.lower().replace('-', '').replace('’', "'")
    w = re.sub(r"[^a-z0-9']", '', w).strip("'")
    return NUM.get(w, w)


def sentences(text):
    """the sentences of a block with their word ranges (quotes and a lone word like "Ever." are sentences too)"""
    words = text.split()
    out, start = [], 0
    for i, w in enumerate(words):
        if re.search(r'[.!?]["”]?$', w) or i == len(words) - 1:
            out.append({'from': start, 'to': i, 'question': w.rstrip('"”').endswith('?')})
            start = i + 1
    return words, out


def recognise(wav, work):
    w16 = os.path.join(work, 'asr16.wav')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', wav, '-ar', '16000', '-ac', '1', w16], check=True)
    prefix = os.path.join(work, 'asr')
    subprocess.run([WHISPER, '-m', WHISPER_MODEL, '-f', w16, '-l', 'en', '-t', '8', '-bs', '5', '-ml', '1', '-sow', '-ojf', '-of', prefix, '-np'],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    segs = json.load(open(prefix + '.json'))['transcription']
    words = []
    for s in segs:
        t = s['text'].strip()
        if t and norm(t):
            words.append({'word': t, 'start': s['offsets']['from'] / 1000, 'end': s['offsets']['to'] / 1000})
    return words


def align(ref, hyp):
    """edit-distance alignment of script words to heard words: errors and, for each script word, the heard word or None"""
    R, H = [norm(w) for w in ref], [norm(w['word']) for w in hyp]
    n, m = len(R), len(H)
    D = np.zeros((n + 1, m + 1), dtype=int)
    D[:, 0], D[0, :] = range(n + 1), range(m + 1)
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            D[i, j] = min(D[i - 1, j] + 1, D[i, j - 1] + 1, D[i - 1, j - 1] + (R[i - 1] != H[j - 1]))
    match, i, j = [None] * n, n, m
    while i > 0 and j > 0:
        if D[i, j] == D[i - 1, j - 1] + (R[i - 1] != H[j - 1]):
            if R[i - 1] == H[j - 1]:
                match[i - 1] = hyp[j - 1]
            i, j = i - 1, j - 1
        elif D[i, j] == D[i - 1, j] + 1:
            i -= 1
        else:
            j -= 1
    return int(D[n, m]), match


def rms_db(x):
    return float(20 * np.log10(np.sqrt(np.mean(np.square(x))) + 1e-9)) if len(x) else -120.0


def measure(wav, text, work):
    x, sr = sf.read(wav, dtype='float32')
    if x.ndim > 1:
        x = x.mean(axis=1)
    words, sents = sentences(text)
    hyp = recognise(wav, work)
    errors, match = align(words, hyp)
    snd = parselmouth.Sound(x.astype(np.float64), sampling_frequency=sr)
    pitch = snd.to_pitch(time_step=0.01, pitch_floor=70, pitch_ceiling=450)
    f0 = pitch.selected_array['frequency']
    ft = pitch.xs()
    voiced = f0 > 0
    st = 12 * np.log2(f0[voiced] / 100.0) if voiced.any() else np.array([0.0])
    endings, falls, rises, moves = [], 0, None, []
    for s in sents:
        last = match[s['to']]
        whole = last is not None
        endings.append(whole)
        if not whole:
            continue
        sel = (ft >= last['start']) & (ft <= last['end'] + 0.05) & voiced
        v = 12 * np.log2(f0[sel] / 100.0)
        if len(v) >= 6:
            h = len(v) // 2
            move = float(np.median(v[h:]) - np.median(v[:h]))
            moves.append(round(move, 2))
            if s['question']:
                rises = move > 0.5
            elif move <= -0.5:
                falls += 1
    last_end = max((w['end'] for w in hyp), default=len(x) / sr)
    tail = x[int(min(len(x), (last_end + 0.15) * sr)):]
    peak = max(rms_db(x[i:i + int(0.05 * sr)]) for i in range(0, max(1, len(x) - int(0.05 * sr)), int(0.05 * sr)))
    first = min((w['start'] for w in hyp), default=0.0)
    n_stat = sum(1 for s in sents if not s['question'])
    return {
        'seconds': round(len(x) / sr, 3), 'rate': sr, 'words': len(words), 'heard': ' '.join(w['word'] for w in hyp),
        'wer': round(errors / len(words), 4), 'endings_whole': f'{sum(endings)}/{len(endings)}',
        'tail_after_last_word_db': round(rms_db(tail), 1) if len(tail) > int(0.02 * sr) else None,
        'end_cut_db': round(rms_db(x[-int(0.015 * sr):]) - peak, 1),
        'statement_falls': f'{falls}/{n_stat}', 'question_rises': rises, 'last_word_moves_st': moves,
        'pitch_median_hz': round(float(np.median(f0[voiced])), 1) if voiced.any() else None,
        'pitch_range_st': round(float(np.percentile(st, 95) - np.percentile(st, 5)), 2),
        'words_per_s': round(len(words) / max(0.1, last_end - first), 2),
    }


def ming_caption(voice, speed):
    """Ming-3.0 reads a built-in voice from a control caption; the caption also carries the pace ("慢速" slow, "中速" medium)"""
    from mlx_audio.tts.models.bailingmm.bailingmm import ming3_instruction
    return ming3_instruction(ip=voice, speed=speed)


def synth(model, cand, text):
    t0 = time.perf_counter()
    parts, sr = [], None
    kw = dict(cand['kw'])
    if 'ming_speed' in kw:
        kw['instruct'] = ming_caption(cand['voice'], kw.pop('ming_speed'))
    elif cand['voice']:
        kw['voice'] = cand['voice']
    for r in model.generate(text=text, **kw):
        parts.append(np.array(r.audio, dtype=np.float32).reshape(-1))
        sr = r.sample_rate
    return np.concatenate(parts), sr, time.perf_counter() - t0


def main():
    out = os.path.abspath(sys.argv[1])
    os.makedirs(out, exist_ok=True)
    from mlx_audio.tts import load
    if '--list-voices' in sys.argv:
        m = load(sys.argv[sys.argv.index('--list-voices') + 1])
        print(getattr(m, 'voices', None))
        return
    only = sys.argv[sys.argv.index('--only') + 1].split(',') if '--only' in sys.argv else None
    zv = sys.argv[sys.argv.index('--zonos-voices') + 1].split(',') if '--zonos-voices' in sys.argv else []
    for c, v in zip([c for c in CANDIDATES if c['repo'] == ZONOS], zv):
        c['voice'], c['id'] = v, f'zonos-{v}'
    results = json.load(open(os.path.join(out, 'results.json'))) if os.path.exists(os.path.join(out, 'results.json')) else {}
    loaded = {}
    for cand in CANDIDATES:
        if (only and cand['id'] not in only) or not cand['voice']:
            continue
        t0 = time.perf_counter()
        if cand['repo'] not in loaded:
            loaded.clear()
            loaded[cand['repo']] = load(cand['repo'])
        model = loaded[cand['repo']]
        load_s = time.perf_counter() - t0
        _, _, warm = synth(model, cand, 'This is a warm up.')
        takes = []
        for b, text in enumerate(BLOCKS):
            audio, sr, secs = synth(model, cand, text)
            wav = os.path.join(out, f'{cand["id"]}-b{b + 1}.wav')
            sf.write(wav, audio, sr, subtype='PCM_16')
            work = os.path.join(out, 'work', f'{cand["id"]}-b{b + 1}')
            os.makedirs(work, exist_ok=True)
            m = measure(wav, text, work)
            m['synth_s'] = round(secs, 2)
            m['rtf'] = round(secs / m['seconds'], 3)
            takes.append(m)
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', wav, '-b:a', '96k', wav[:-4] + '.mp3'], check=True)
            print(cand['id'], f'b{b + 1}', json.dumps(m, ensure_ascii=False), flush=True)
        results[cand['id']] = {'repo': cand['repo'], 'voice': cand['voice'], 'load_s': round(load_s, 1), 'warmup_s': round(warm, 2), 'takes': takes}
        json.dump(results, open(os.path.join(out, 'results.json'), 'w'), indent=1, ensure_ascii=False)
    print('\nid | rtf | wer | endings whole | statements falling | question rises | worst tail dB | worst end cut dB | pitch range st | words/s')
    for k, r in results.items():
        T = r['takes']
        tot = lambda f: (sum(int(t[f].split('/')[0]) for t in T), sum(int(t[f].split('/')[1]) for t in T))
        e, s = tot('endings_whole'), tot('statement_falls')
        tails = [t['tail_after_last_word_db'] for t in T if t['tail_after_last_word_db'] is not None]
        print(f"{k} | {np.mean([t['rtf'] for t in T]):.3f} | {np.mean([t['wer'] for t in T]):.3f} | {e[0]}/{e[1]} | {s[0]}/{s[1]} | "
              f"{[t['question_rises'] for t in T if t['question_rises'] is not None]} | {max(tails) if tails else '-'} | {max(t['end_cut_db'] for t in T)} | "
              f"{np.mean([t['pitch_range_st'] for t in T]):.1f} | {np.mean([t['words_per_s'] for t in T]):.2f}")


if __name__ == '__main__':
    main()
