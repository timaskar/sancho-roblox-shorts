// The sancho engine used as a library: its modules are imported from a checkout by path, nothing in it is changed.
// SANCHO_ENGINE names the checkout; the default is a folder `sancho-engine` next to this repository.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
export const ENGINE = path.resolve(process.env.SANCHO_ENGINE ?? path.join(ROOT, '..', 'sancho-engine'));
export const LIB = path.resolve(process.env.SANCHO_OWN_LIBRARY ?? path.join(ROOT, 'library'));
export const eng = (rel) => import(pathToFileURL(path.join(ENGINE, rel)).href);
export const readJson = (p) => JSON.parse(fs.readFileSync(p, 'utf8'));
export const writeJson = (p, x) => { fs.mkdirSync(path.dirname(p), { recursive: true }); fs.writeFileSync(p, `${JSON.stringify(x, null, 1)}\n`); };

if (!fs.existsSync(path.join(ENGINE, 'packages/core/src/index.ts'))) throw new Error(`no engine checkout at ${ENGINE}: set SANCHO_ENGINE`);

/** the engine's core, its shot rules and pose table, and this library's data for it */
export async function loadEngine() {
  const core = await eng('packages/core/src/index.ts');
  const { withEngineRules } = await eng('packages/pipeline/src/engine-rules.ts');
  const rules = withEngineRules(readJson(path.join(ENGINE, 'packages/pipeline/data/shots-rules.json')));
  const poses = readJson(path.join(ENGINE, 'packages/core/test/fixtures/lib/poses-2026-11-13.json'));
  const rigs = readJson(path.join(LIB, 'rigs.json')).actors;
  const whProps = readJson(path.join(LIB, 'wh-props.json'));
  const zones = readJson(path.join(LIB, 'zones.json'));
  return { core, rules, poses, rigs, whProps, zones };
}

/** the evaluation context of a plan in the SHOTS vocabulary, as the engine's build makes it */
export function makeCtx(E, plan, words, id = 'own/episode') {
  const episode = E.core.importShots(plan, words, id);
  const resolved = E.core.resolveEpisode(episode, E.rules);
  const F = E.rules.frame;
  const frame = { top: F.safe.top, right: F.safe.right, left: F.safe.left, head_target: F.head_target, hero_target: F.hero_target, head_min: F.head_min_auto ?? F.head_min, caption_band: F.caption_band };
  return { episode, resolved, poses: E.poses, rigs: E.rigs, whProps: E.whProps, frame };
}

export const FONTS = { SanchoBlack: 'fonts/Montserrat-Black.ttf' };
export const FFMPEG_DIR = fs.existsSync('/opt/homebrew/opt/ffmpeg-full/bin') ? '/opt/homebrew/opt/ffmpeg-full/bin' : null;
if (FFMPEG_DIR && !process.env.PATH.split(':').includes(FFMPEG_DIR)) process.env.PATH = `${FFMPEG_DIR}:${process.env.PATH}`;
