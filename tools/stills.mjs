// Check sheets of the library: every pose, every face of every character, every place from every camera rig.
//   node tools/stills.mjs poses|cast|zones OUT_DIR
// Frames are written as PNG; tools/sheet.py lays them out on one picture.
import fs from 'node:fs';
import path from 'node:path';
import { eng, loadEngine, makeCtx, LIB, FONTS } from './engine.mjs';

const [mode, outArg] = process.argv.slice(2);
const OUT = path.resolve(outArg);
fs.mkdirSync(OUT, { recursive: true });
const E = await loadEngine();
const { HeadlessRenderer } = await eng('packages/render/src/node/headless.ts');
const { encodePng } = await eng('packages/assets/src/png.ts');

const shots = [];   // { name, zone, actors: { Key: { role, pose, face, tag } }, rig, on }
const MOODS = ['calm', 'joy', 'smirk', 'pride', 'anger', 'fear', 'horror', 'cry', 'confusion'];
if (mode === 'poses') {
  for (const p of Object.keys(E.poses)) shots.push({ name: p, zone: 'school', actors: { Max: { role: 'max', pose: p, face: 'calm' } }, rig: 'medium', on: 'Max' });
} else if (mode === 'cast') {
  const roles = Object.keys(E.rigs).map((k) => k.split('__')[0]);
  roles.forEach((role, i) => MOODS.forEach((m, j) => shots.push({ name: `${role}-${m}`, zone: ['street', 'school', 'home', 'office'][(i + j) % 4], actors: { A: { role, pose: 'stand_neutral', face: m, tag: j === 0 ? 'LVL 1' : undefined } }, rig: j % 3 === 2 ? 'medium' : 'close', on: 'A' })));
} else if (mode === 'zones') {
  for (const zone of Object.keys(E.zones)) {
    for (const rig of ['face', 'close', 'medium', 'low', 'worm', 'high', 'top', 'wide']) shots.push({ name: `${zone}-${rig}`, zone, actors: { Max: { role: 'max', pose: 'stand_neutral', face: 'joy', tag: 'LVL 1' } }, rig, on: 'Max' });
    shots.push({ name: `${zone}-two`, zone, actors: { Max: { role: 'max', pose: 'stand_neutral', face: 'fear', place: [1.4, 0, 30] }, Brock: { role: 'brock', pose: 'arms_crossed', face: 'smirk', place: [-1.4, 0.4, -30], tag: 'LVL 60' } }, rig: 'medium', on: 'Max', with: 'Brock' });
    shots.push({ name: `${zone}-crowd`, zone, actors: { Max: { role: 'max', pose: 'stand_neutral', face: 'calm' }, Sis: { role: 'sister', pose: 'wave_hi', face: 'joy', place: [2.2, 1.2, -20] }, Dad: { role: 'dad', pose: 'proud_hands_hips', face: 'pride', place: [-2.2, 1.2, 20] }, Gp: { role: 'grandpa', pose: 'thinking_chin', face: 'calm', place: [3.8, 2.6, -20] } }, rig: 'wide', on: 'Max', group: true });
  }
} else throw new Error('mode: poses, cast or zones');

const words = shots.map((s, i) => ({ i, word: `w${i}`, start: i, end: i + 0.5 }));
const cast = {};
const plan = {
  voice_map: '', start: 0, end: shots.length, fps: 30, lead: 0, light: null, actors: cast,
  shots: shots.map((s, i) => {
    const c = E.zones[s.zone].marks.center.pos;
    const actors = {};
    for (const [k, a] of Object.entries(s.actors)) {
      const key = `${k}${i}`;
      cast[key] = { role: a.role, outfit: 1 };
      // the pose and the face are an act on the shot's word, as the autoplan writes them (a shot without an act gets the
      // rules' own reaction to its key word)
      actors[key] = { place: a.place ?? [0, 0, 0], pose: 'stand_neutral', face: 'calm', act: [{ w: i, dur: 0.1, ease: 'snap', pose: a.pose, face: a.face }], ...(a.tag ? { tag: a.tag } : {}) };
    }
    const cam = { rig: s.rig, rig_locked: true, on: `${s.on}${i}`, ...(s.with ? { with: `${s.with}${i}` } : {}), ...(s.group ? { group: true } : {}) };
    return { w: i, check: `w${i}`, at: [c[0], 0, c[2], 0], emo: 'joy', actors, cam, fx_auto: false };
  }),
};
const ctx = makeCtx(E, plan, words, `own/sheet-${mode}`);
const [W, H] = mode === 'zones' ? [540, 960] : [360, 640];
const r = await HeadlessRenderer.start({ library: LIB, width: W, height: H, mode: 'preview', fonts: FONTS });
const missing = new Set();
const t0 = Date.now();
try {
  for (let i = 0; i < shots.length; i++) {
    const f = await r.render(E.core.evaluate(ctx, i + 0.7));
    for (const m of f.missing) missing.add(m);
    fs.writeFileSync(path.join(OUT, `${String(i).padStart(3, '0')}-${shots[i].name}.png`), encodePng({ width: f.width, height: f.height, channels: 4, data: f.rgba }));
  }
} finally { await r.close(); }
console.log(`${shots.length} stills in ${((Date.now() - t0) / 1000).toFixed(1)} s, missing: ${JSON.stringify([...missing])}`);
