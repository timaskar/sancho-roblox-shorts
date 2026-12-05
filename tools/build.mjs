// One video from its script, on the sancho engine used as a library:
//   script.json -> words (the voice map, or an estimate before the voice exists) -> autoplan -> shot rules -> solver
//   -> gates -> asset check and stills -> picture (own renderer) -> finish (captions, mix, encode) -> checks
//
//   node tools/build.mjs episodes/<slug> [--to plan|solve|gates|stills|picture|finish|check] [--draft] [--workers N]
//
// Every stage is timed; the log is written to <episode>/build/build-log.json.
import fs from 'node:fs';
import path from 'node:path';
import { eng, loadEngine, makeCtx, readJson, writeJson, LIB, ROOT, FONTS } from './engine.mjs';

const args = process.argv.slice(2);
const EP = path.resolve(args[0]);
const opt = (name, dflt) => (args.includes(name) ? args[args.indexOf(name) + 1] : dflt);
const STAGES = ['plan', 'solve', 'gates', 'stills', 'picture', 'finish', 'check'];
const TO = opt('--to', 'check');
const DRAFT = args.includes('--draft');
const upTo = (s) => STAGES.indexOf(s) <= STAGES.indexOf(TO);
const OUT = path.join(EP, DRAFT ? 'build-draft' : 'build');
fs.mkdirSync(OUT, { recursive: true });

const log = [];
const timed = async (stage, fn) => {
  const t0 = performance.now();
  const note = await fn();
  const seconds = +((performance.now() - t0) / 1000).toFixed(2);
  log.push({ stage, seconds, ...(note ?? {}) });
  console.log(`[${stage}] ${seconds} s${note?.note ? `: ${note.note}` : ''}`);
  writeJson(path.join(OUT, 'build-log.json'), { episode: path.basename(EP), draft: DRAFT, at: new Date().toISOString(), stages: log });
};

const E = await loadEngine();
const { core } = E;
const script = readJson(path.join(EP, 'script.json'));
const slug = script.slug ?? path.basename(EP);
let ctx, plan, words, estimated = false;
const voiceWav = path.join(EP, 'voice', 'paced', 'voice-paced.wav');
const voiceMap = path.join(EP, 'voice', 'paced', 'voice-map-paced.json');

await timed('plan', async () => {
  if (fs.existsSync(voiceMap)) words = readJson(voiceMap).lines.flatMap((l) => l.words).map((w, i) => ({ i, word: w.word, start: w.start, end: w.end }));
  else { words = core.estimateWords(script, script.rate ?? 2.8); estimated = true; }
  plan = core.autoplan(script, words, E.zones, { voiceMap: path.relative(OUT, voiceMap), voice: path.relative(OUT, voiceWav), tail: script.tail ?? 0.6, hide: [] });
  // what the script adds over the autoplan: options of cast members (the size of a sign) and fields of single shots
  for (const [name, o] of Object.entries(script.cast_options ?? {})) if (plan.actors[name]) Object.assign(plan.actors[name], o);
  script.phrases.forEach((ph, i) => {
    const s = plan.shots[i];
    if (ph.shot) for (const [k, v] of Object.entries(ph.shot)) s[k] = k === 'cam' ? { ...s.cam, ...v } : v;
    if (ph.emo) s.emo = ph.emo;
    // a sign that changes inside the shot: [word of the phrase, new text, role (the phrase's first actor)]
    for (const [k, tag, who] of ph.tag_steps ?? []) {
      const role = who ?? ph.actors[0].role;
      const key = Object.keys(s.actors).find((a) => (plan.actors[a]?.role ?? plan.actors[plan.actors[a]?.variant_of]?.role) === role);
      if (!key) throw new Error(`phrase ${ph.n}: no ${role} in the shot for a sign step`);
      s.actors[key].act.push({ w: s.w + k, dur: 0.05, ease: 'snap', tag });
    }
  });
  writeJson(path.join(OUT, 'plan.json'), plan);
  ctx = makeCtx(E, plan, words, `own/${slug}`);
  if (ctx.resolved.errors?.length) throw new Error(`plan errors:\n${ctx.resolved.errors.join('\n')}`);
  const dur = plan.end - plan.start;
  return { note: `${script.phrases.length} phrases, ${words.length} words${estimated ? ' (estimated, no voice yet)' : ''}, ${dur.toFixed(1)} s, ${ctx.resolved.shots.length} shots`, words: words.length, seconds_of_video: +dur.toFixed(2), shots: ctx.resolved.shots.length, estimated };
});

const gatesPkg = await eng('packages/gates/src/index.ts');
const F = E.rules.frame;
const world = gatesPkg.loadWorld(readJson(path.join(LIB, 'world.json')));

// the gates of one shot (frame, world, phrase cast, intent): the engine's runGates (pipeline/src/gates.ts) over this
// library's own world; the hub's asset and audio catalog gates do not apply here
const { mergeSpans, captionBoxAt, GATE_STEP } = await eng('packages/pipeline/src/gates.ts');
function shotFindings(s) {
  const G = gatesPkg, ep = ctx.episode, ms = [], fms = [], probes = [], out = [];
  for (const t of G.sampleTimes(s, GATE_STEP, true)) {
    const st = core.evaluate(ctx, t);
    const fm = { ...G.measure(st, s, ctx.rigs, ep.cast), caption: captionBoxAt(ctx, t) };
    fms.push(fm);
    for (const f of G.judge(fm, s, F)) probes.push({ ...f, t });
    const wm = G.worldMeasure(st, s, world, ctx.rigs, ep.cast);
    ms.push(wm);
    for (const f of G.judgeWorld(wm, s)) probes.push({ ...f, t });
  }
  out.push(...mergeSpans(probes, GATE_STEP, s.t0 + (s.cam.whip_dur ?? 0)));
  out.push(...G.phraseCastFindings(ms, s, ep.cast), ...G.intentFindings(fms, ms, s));
  return { findings: out, samples: fms.length };
}
// how bad a shot looks: a tiny head (5.3) is the worst, then an actor of the phrase out of frame (2.1) and a hidden
// face (5.4); other errors count once, warnings a quarter
const WEIGHT = { '5.3': 6, '2.1': 3, '5.4': 2 };
const badness = (fs) => fs.reduce((a, f) => a + (f.severity === 'error' ? (WEIGHT[f.requirement] ?? 1) : f.severity === 'warning' ? 0.25 : 0), 0);

if (upTo('solve') && !args.includes('--no-solve')) await timed('solve', async () => {
  const { solvePlan, SOLVE_BUDGET, unitsPerShot } = await eng('packages/pipeline/src/solve.ts');
  const shots = ctx.resolved.shots, n = shots.length;
  const raw = structuredClone(shots);
  const r = solvePlan(ctx, world, F, { units: unitsPerShot(n), shotMs: SOLVE_BUDGET.shotMs });
  // the solver moves cameras and actors to clear its findings; where its answer looks worse than the composition it
  // started from (it pulled a two-shot back until the heads were tiny), the composition stays
  const kept = [], choice = [];
  const tally = (fs) => fs.filter((f) => f.severity === 'error').reduce((a, f) => ({ ...a, [f.requirement]: (a[f.requirement] ?? 0) + 1 }), {});
  for (let i = 0; i < n; i++) {
    const solved = shots[i];
    const fsS = shotFindings(solved).findings, bs = badness(fsS);
    shots[i] = raw[i];
    const fsR = shotFindings(raw[i]).findings, br = badness(fsR);
    if (bs <= br) shots[i] = solved; else kept.push(i + 1);
    choice.push({ shot: i + 1, raw: tally(fsR), solved: tally(fsS), took: bs <= br ? 'solved' : 'raw' });
  }
  writeJson(path.join(OUT, 'solve.json'), { heroes: r.heroes, staging: r.staging, cameras: r.cameras, anchors: r.anchors, unsolved: r.unsolved, composition_kept: kept, choice });
  return { note: `camera changes ${r.cameras.length}, staging moves ${r.staging.length}, unsolved shots ${r.unsolved.length}, composition kept over the solver in ${kept.length} (${kept.join(', ')})`, unsolved: r.unsolved.length, kept: kept.length };
});

if (upTo('gates')) await timed('gates', async () => {
  const G = gatesPkg, shots = ctx.resolved.shots, findings = [];
  let samples = 0;
  for (const s of shots) { const r = shotFindings(s); samples += r.samples; findings.push(...r.findings); }
  const classes = shots.map((s) => { const st = core.evaluate(ctx, (s.t0 + s.t1) / 2); return G.classOf(st, G.measure(st, s, ctx.rigs, ctx.episode.cast), G.worldMeasure(st, s, world, ctx.rigs, ctx.episode.cast).seen ?? []); });
  findings.push(...G.varietyFindings(classes));
  const motion = G.motionGates(ctx);
  findings.push(...motion.findings);
  const count = (sev) => findings.filter((f) => f.severity === sev).length;
  const byReq = {};
  for (const f of findings) if (f.severity === 'error') byReq[f.requirement] = (byReq[f.requirement] ?? 0) + 1;
  writeJson(path.join(OUT, 'gates.json'), { samples, errors: count('error'), warnings: count('warning'), errorsByRequirement: byReq, motion: motion.stats, findings });
  return { note: `${samples} sampled frames: errors ${count('error')}, warnings ${count('warning')}${count('error') ? ` (${Object.entries(byReq).map(([k, v]) => `${k}: ${v}`).join(', ')})` : ''}`, errors: count('error'), warnings: count('warning') };
});

const { HeadlessRenderer } = await eng('packages/render/src/node/headless.ts');
if (upTo('stills')) await timed('stills', async () => {
  // one small frame in the middle of every shot: what the library lacks is known before the picture, and the frames
  // make a contact sheet for the eye
  const { encodePng } = await eng('packages/assets/src/png.ts');
  const dir = path.join(OUT, 'stills');
  fs.rmSync(dir, { recursive: true, force: true });
  fs.mkdirSync(dir, { recursive: true });
  const r = await HeadlessRenderer.start({ library: LIB, width: 360, height: 640, mode: 'preview', fonts: FONTS, hide: [] });
  const missing = {};
  try {
    for (const [i, s] of ctx.resolved.shots.entries()) {
      // late in the shot: the act on the key word has happened
      const t = s.t0 + (s.t1 - s.t0) * 0.8;
      const f = await r.render(core.evaluate(ctx, t));
      for (const m of f.missing) (missing[m] ??= []).push(i + 1);
      fs.writeFileSync(path.join(dir, `${String(i + 1).padStart(3, '0')}-${String(s.check ?? '').replace(/[^A-Za-z0-9]/g, '')}.png`), encodePng({ width: f.width, height: f.height, channels: 4, data: f.rgba }));
    }
  } finally { await r.close(); }
  writeJson(path.join(OUT, 'assets-check.json'), { missing });
  if (Object.keys(missing).length && !DRAFT) throw new Error(`missing assets: ${JSON.stringify(missing)}`);
  return { note: `${ctx.resolved.shots.length} stills, missing assets: ${Object.keys(missing).length ? JSON.stringify(missing) : 'none'}` };
});

const picture = path.join(OUT, 'picture.mp4');
let frames = 0;
const fps = ctx.episode.fps;
if (upTo('picture')) await timed('picture', async () => {
  const { frameRange, pictureJob } = await eng('packages/pipeline/src/build.ts');
  const { renderVideo } = await eng('packages/backends/own/src/video.ts');
  const { writeManifest } = await eng('packages/assets/src/manifest.ts');
  writeManifest(LIB);
  const r = frameRange({ ctx });
  const job = pictureJob({ ctx }, r);
  frames = job.frames;
  let last = 0;
  const res = await renderVideo({
    library: LIB, hide: [], frames: job.frames, fps: job.fps, state: job.state, shots: job.shots, out: picture,
    cacheDir: path.join(ROOT, '.cache', 'segments'), quality: DRAFT ? 'draft' : 'final', mode: 'final', fonts: FONTS,
    ...(opt('--workers') ? { workers: Number(opt('--workers')) } : {}),
    onProgress: (p) => { if (p.done - last >= 600 || p.done === p.total) { last = p.done; console.log(`  picture ${p.done}/${p.total}`); } },
  });
  const drawn = res.shots.filter((s) => !s.cached).length;
  return { note: `${res.frames} frames, ${res.workers} pages, drawn shots ${drawn}, from cache ${res.shots.length - drawn}${res.msPerFrame ? `, ${res.msPerFrame.toFixed(1)} ms per drawn frame` : ''}, codec ${res.codec}`,
    frames: res.frames, workers: res.workers, drawn, cached: res.shots.length - drawn, msPerFrame: res.msPerFrame ?? null, codec: res.codec };
});

const media = await eng('packages/media/src/index.ts');
const final = path.join(OUT, `${slug}.mp4`);
if (upTo('finish')) await timed('finish', async () => {
  if (!fs.existsSync(voiceWav)) throw new Error(`no voice at ${voiceWav}: the finish is not made without the voice`);
  const ep = ctx.episode;
  // sounds: a whoosh on every change of place (the flash frame), the script's own sounds on their key words
  const cues = [];
  ctx.resolved.shots.forEach((s) => { if (s._flash) cues.push({ id: 'own-whoosh', t: +(s.t0 - 0.08).toFixed(3), gain_db: -4 }); });
  script.phrases.forEach((ph, i) => {
    const sh = plan.shots[i];
    const keyW = sh.actors[Object.keys(sh.actors)[0]].act[0].w;
    for (const id of ph.sfx ?? []) cues.push({ id: `own-${id}`, t: +words[keyW].start.toFixed(3), gain_db: ph.sfx_gain ?? -2 });
    for (const [k, id, g] of ph.sfx_at ?? []) cues.push({ id: `own-${id}`, t: +words[sh.w + k].start.toFixed(3), gain_db: g ?? ph.sfx_gain ?? -2 });
  });
  cues.sort((a, b) => a.t - b.t);
  writeJson(path.join(OUT, 'sfx-cues.json'), cues);
  const capWords = ep.words.filter((w) => w.start < ep.end).map((w) => ({ word: w.word, start: +(w.start - ep.start).toFixed(4), end: +(Math.min(w.end, ep.end) - ep.start).toFixed(4) }));
  const res = media.finish({
    picture, fps, frames, words: capWords, accent: ep.accent || undefined, voice: voiceWav, voiceStart: ep.start,
    music: script.music ?? 'own-loop', sfxCues: cues, catalog: path.join(ROOT, 'audio', 'sources-catalog.json'), font: media.CAPTION_FONT,
    lut: null, sharpen: 'none', flashColor: E.rules.flash_color, flashes: ctx.resolved.shots.filter((s) => s._flash).map((s) => +s.t0.toFixed(4)),
    x264Preset: DRAFT ? 'medium' : 'slow', out: final, work: path.join(OUT, 'finish'),
  });
  return { note: `${res.info.frames} frames, ${res.info.durationS.toFixed(2)} s, ${res.mix.master.I.toFixed(1)} LUFS, peak ${res.mix.master.TP.toFixed(1)} dBTP, music ${res.mix.musicUnderVoiceLu?.toFixed?.(1)} LU under the voice, ${cues.length} sounds, ${(fs.statSync(final).size / 1e6).toFixed(1)} MB (captions ${res.seconds.captions.toFixed(1)} s, mix ${res.seconds.mix.toFixed(1)} s, encode ${res.seconds.encode.toFixed(1)} s)`,
    lufs: res.mix.master.I, truePeak: res.mix.master.TP, bytes: fs.statSync(final).size, sounds: cues.length, flashes: ctx.resolved.shots.filter((s) => s._flash).length };
});

if (upTo('check')) await timed('check', async () => {
  // the finished file as a viewer gets it: length, size, loudness, and the words a recogniser hears in it
  const tools = media.mediaTools();
  const info = media.probe(tools, final);
  const loud = media.fileLoudness(tools, final);
  const report = { file: path.basename(final), info, loudness: loud };
  let note = `${info.width}x${info.height}, ${info.fps} fps, ${info.durationS.toFixed(2)} s, ${loud ? `${loud.I.toFixed(1)} LUFS, ${loud.TP.toFixed(1)} dBTP` : 'no loudness'}`;
  if (tools.has('whisper') && tools.whisperModel) {
    fs.mkdirSync(path.join(OUT, 'asr'), { recursive: true });
    const heard = media.recognize(tools, final, { work: path.join(OUT, 'asr') });
    const clean = (w) => core.cleanWord(w).replace(/[^a-z0-9']/g, '');
    const A = words.map((w) => clean(w.word)).filter(Boolean), B = heard.words.map((w) => clean(w.word)).filter(Boolean);
    const D = Array.from({ length: A.length + 1 }, (_, i) => Array.from({ length: B.length + 1 }, (_, j) => (i === 0 ? j : j === 0 ? i : 0)));
    for (let i = 1; i <= A.length; i++) for (let j = 1; j <= B.length; j++) D[i][j] = Math.min(D[i - 1][j] + 1, D[i][j - 1] + 1, D[i - 1][j - 1] + (A[i - 1] === B[j - 1] ? 0 : 1));
    // what differs, script word -> heard word (null: missing or extra), to tell a misheard word from a number written out
    const diffs = [];
    for (let i = A.length, j = B.length; i > 0 || j > 0;) {
      if (i > 0 && j > 0 && D[i][j] === D[i - 1][j - 1] + (A[i - 1] === B[j - 1] ? 0 : 1)) { if (A[i - 1] !== B[j - 1]) diffs.push([A[i - 1], B[j - 1]]); i--; j--; }
      else if (i > 0 && D[i][j] === D[i - 1][j] + 1) { diffs.push([A[i - 1], null]); i--; }
      else { diffs.push([null, B[j - 1]]); j--; }
    }
    report.asr = { model: heard.model, words: A.length, heard: B.length, wer: +(D[A.length][B.length] / A.length).toFixed(4), diffs: diffs.reverse() };
    note += `, recognised ${B.length} of ${A.length} words, word error ${(report.asr.wer * 100).toFixed(2)}%`;
  } else note += ', no speech recogniser: words not checked';
  writeJson(path.join(OUT, 'check.json'), report);
  return { note, ...report };
});
console.log(`done: ${path.relative(ROOT, OUT)}`);
