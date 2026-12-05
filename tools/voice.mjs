// The voice of one episode with a local model, through the engine's own voice path (the one the channel's ElevenLabs
// voice takes): the approved script (script-locked-v1.md and its sha256) -> blocks of whole sentences (prepareVoice) ->
// gate 3.1 (the text word for word) -> one take per block from the local model -> the engine's assembly and pacing
// (pauses to the channel's norms) -> the engine's ear check (cut words, clicks, loudness steps between blocks).
//
//   node tools/voice.mjs episodes/<slug> --repo <model repo> [--voice <name>] [--kw '{"lang_code":"en"}'] [--retakes 3]
//
// tools/tts_worker.py does the model work in one Python process (SANCHO_TTS_PYTHON names its interpreter): the take,
// word times from a forced aligner, and checks of every take by ear numbers. A take that fails them (a sentence whose
// last word the recogniser does not hear, noise after the last word, a cut at the end, misheard words) is read again,
// up to --retakes times, and the best one is kept. Everything is logged in <episode>/voice/local-takes.json.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { spawn } from 'node:child_process';
import readline from 'node:readline';
import { eng, readJson, writeJson, ROOT } from './engine.mjs';

const args = process.argv.slice(2);
const EP = path.resolve(args[0]);
const opt = (name, dflt) => (args.includes(name) ? args[args.indexOf(name) + 1] : dflt);
const REPO = opt('--repo');
const VOICE = opt('--voice', null);
const KW = JSON.parse(opt('--kw', '{"lang_code":"en"}'));
const RETAKES = Number(opt('--retakes', 3));
if (!REPO) throw new Error('--repo: the model to read with');
const voiceDir = path.join(EP, 'voice');
fs.mkdirSync(voiceDir, { recursive: true });

// ---- the approved text: the lines of the script, numbered; its sha256 is the approval
const script = readJson(path.join(EP, 'script.json'));
const md = `${script.phrases.map((p, i) => `${i + 1}. ${p.text}`).join('\n')}\n`;
const locked = path.join(EP, 'script-locked-v1.md');
if (fs.existsSync(locked) && fs.readFileSync(locked, 'utf8') !== md) throw new Error('script-locked-v1.md differs from script.json: the approved text changed; lock a new version');
fs.writeFileSync(locked, md);
fs.writeFileSync(locked.replace(/\.md$/, '.sha256'), `${crypto.createHash('sha256').update(md).digest('hex')}  script-locked-v1.md\n`);

// ---- the worker
const py = process.env.SANCHO_TTS_PYTHON ?? 'python3';
const worker = spawn(py, ['-I', path.join(ROOT, 'tools', 'tts_worker.py')], { stdio: ['pipe', 'pipe', 'inherit'], env: { ...process.env, HF_HUB_DISABLE_TELEMETRY: '1', DO_NOT_TRACK: '1' } });
const lines = readline.createInterface({ input: worker.stdout });
const waiting = [];
lines.on('line', (l) => { if (l.startsWith('{')) waiting.shift()?.(JSON.parse(l)); });
const ask = (cmd) => new Promise((resolve) => { waiting.push(resolve); worker.stdin.write(`${JSON.stringify(cmd)}\n`); });

const t0 = performance.now();
const loaded = await ask({ cmd: 'load', repo: REPO, voice: VOICE, kw: KW });
if (!loaded.ok) throw new Error(`worker: ${loaded.error}`);
console.log(`model ${REPO} ${VOICE ?? ''} loaded in ${loaded.load_s} s`);

/** a float WAV written by the worker (48 kHz mono, pcm_f32le) as samples */
function readF32Wav(file) {
  const b = fs.readFileSync(file);
  let p = 12;
  while (p < b.length) {
    const id = b.toString('ascii', p, p + 4), size = b.readUInt32LE(p + 4);
    if (id === 'data') return new Float32Array(b.buffer.slice(b.byteOffset + p + 8, b.byteOffset + p + 8 + size));
    p += 8 + size + (size % 2);
  }
  throw new Error(`${file}: no data chunk`);
}

/** times for every character of the text the engine sent (its delivery tag included), from the times of its words */
function charTimes(text, spoken, words) {
  const chars = Array.from(text), st = new Array(chars.length).fill(0), en = new Array(chars.length).fill(0);
  const off = text.indexOf(spoken);
  const spans = [...spoken.matchAll(/\S+/g)].map((m) => [off + m.index, off + m.index + m[0].length]);
  // a word the aligner left without time sits between its neighbours
  const W = words.map((w) => ({ ...w }));
  for (let k = 0; k < W.length; k++) {
    if (W[k].start != null) continue;
    const prev = W.slice(0, k).reverse().find((w) => w.end != null), next = W.slice(k + 1).find((w) => w.start != null);
    W[k].start = prev?.end ?? 0;
    W[k].end = next?.start ?? W[k].start + 0.2;
  }
  let lastEnd = W.length ? W[0].start : 0;
  spans.forEach(([a, b], k) => {
    const s = W[k]?.start ?? lastEnd, e = Math.max(s, W[k]?.end ?? s + 0.2), L = b - a;
    for (let i = a; i < b; i++) { st[i] = s + ((e - s) * (i - a)) / L; en[i] = s + ((e - s) * (i - a + 1)) / L; }
    // the gap after the word belongs to the space before the next one
    const nextStart = W[k + 1]?.start ?? e;
    for (let i = b; i < (spans[k + 1]?.[0] ?? chars.length); i++) { st[i] = e; en[i] = Math.max(e, nextStart); }
    lastEnd = e;
  });
  for (let i = 0; i < (spans[0]?.[0] ?? 0); i++) { st[i] = W[0]?.start ?? 0; en[i] = W[0]?.start ?? 0; }
  return { characters: chars, character_start_times_seconds: st, character_end_times_seconds: en };
}

/** how bad a take sounds by the numbers: a lost sentence ending is the worst, then a cut end, noise, misheard words */
const badness = (c) => 3 * (c.endings_whole[1] - c.endings_whole[0]) + (c.end_cut_db > -30 ? 2 : 0) + (c.tail_db != null && c.tail_db > -45 ? 1 : 0) + 10 * c.wer
  + 0.5 * c.rising_statements.length + 0.5 * c.falling_questions.length;

const log = { model: REPO, voice: VOICE, kw: KW, retakes_allowed: RETAKES, load_s: loaded.load_s, blocks: [] };
let blockNo = 0;
const provider = {
  name: `local ${REPO}${VOICE ? ` ${VOICE}` : ''}`,
  async generate(text) {
    // the engine prepends its ElevenLabs delivery tag to every block; a local model reads only the words
    const spoken = text.replace(/\s*\[[^\]]*\]\s*/g, ' ').trim();
    const id = crypto.createHash('sha256').update(spoken).digest('hex').slice(0, 10);
    const tries = [];
    let best = null;
    for (let attempt = 0; attempt <= RETAKES; attempt++) {
      const out = path.join(voiceDir, 'takes', `${String(blockNo + 1).padStart(2, '0')}-${id}-${attempt}.wav`);
      const r = await ask({ cmd: 'say', text: spoken, out, attempt, repo: REPO });
      if (!r.ok) throw new Error(`worker: ${r.error}`);
      const bad = +badness(r.checks).toFixed(3);
      tries.push({ attempt, file: path.relative(EP, out), seconds: r.seconds, synth_s: r.synth_s, align_s: r.align_s, badness: bad, ...r.checks });
      console.log(`  block ${blockNo + 1} take ${attempt}: ${r.seconds} s in ${r.synth_s} s, word error ${(r.checks.wer * 100).toFixed(1)}%, endings ${r.checks.endings_whole.join('/')}, tail ${r.checks.tail_db} dB, end ${r.checks.end_cut_db} dB, tone up at the end of [${r.checks.rising_statements.join(' ')}]${bad ? ` -> ${bad}` : ''}`);
      if (!best || bad < best.bad) best = { r, bad, out, attempt };
      if (bad === 0) break;
    }
    log.blocks.push({ block: ++blockNo, text: spoken, kept: best.attempt, tries });
    writeJson(path.join(voiceDir, 'local-takes.json'), log);
    return { pcm: readF32Wav(best.out), rate: 48000, alignment: charTimes(text, spoken, best.r.words) };
  },
};

const ops = await eng('packages/media/src/voice-ops.ts');
const rec = await ops.voiceRecord(EP, { provider, by: 'tools/voice.mjs', budget: 1e9, voiceDir });
worker.stdin.end();
const errs = (rec.findings ?? []).filter((f) => f.severity === 'error');
if (errs.length) throw new Error(`gate 3.1: ${errs.map((f) => f.text ?? JSON.stringify(f)).join('; ')}`);
const recordS = (performance.now() - t0) / 1000;
const t1 = performance.now();
const paced = ops.voicePace(EP, { voiceDir, by: 'tools/voice.mjs' });
const ear = ops.earCheck(EP, { voiceDir });
writeJson(path.join(voiceDir, 'ear-check.json'), ear);
log.record_s = +recordS.toFixed(1);
log.pace_s = +((performance.now() - t1) / 1000).toFixed(1);
log.result = { assembled_s: paced.assembledS, paced_s: paced.pacedS, pause_edits: paced.edits, words: paced.words, pause_gates: paced.gates, moved_line_cuts: paced.movedCuts?.length ?? 0, ear: { loud_off: ear.loudOff, joins: ear.joins, longest: ear.longest } };
writeJson(path.join(voiceDir, 'local-takes.json'), log);
const tries = log.blocks.reduce((s, b) => s + b.tries.length, 0);
console.log(`voice: ${log.blocks.length} blocks, ${tries} takes (${tries - log.blocks.length} retakes) in ${log.record_s} s; assembled ${paced.assembledS.toFixed(1)} s -> paced ${paced.pacedS.toFixed(1)} s (${paced.edits} pause edits); pause gates ${paced.gates.map((g) => `${g.severity}: ${g.text ?? ''}`).join('; ') || 'clean'}; ear: ${ear.joins.length} bad joins, ${ear.loudOff.length} blocks off in loudness`);
