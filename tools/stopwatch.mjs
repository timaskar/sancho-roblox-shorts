#!/usr/bin/env node
// Stopwatch of the batch. Every piece of work on a video is a pair of lines (start, end) in timing/events.jsonl,
// so the speed of making a video is read from a log written while the work happened, not estimated afterwards.
//
//   node tools/stopwatch.mjs mark <video> <stage> start|end [--who name] [--note text]
//   node tools/stopwatch.mjs run  <video> <stage> [--who name] [--note text] -- <command ...>
//   node tools/stopwatch.mjs report [--json]
//
// <video> is an episode id (ep01 ... ep05) or _setup for work done once for the whole batch.
// A stage may be opened and closed many times (every fix is another pair); the report sums the pairs.

import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const LOG = process.env.STOPWATCH_LOG || path.join(ROOT, 'timing', 'events.jsonl');

/** Stages in the order a video goes through them; anything else is refused so the report stays comparable. */
export const STAGES = ['script', 'voice', 'plan', 'render', 'finish', 'check', 'fix'];
export const SETUP_STAGES = ['clone', 'install', 'study', 'bench', 'voice', 'design', 'library', 'tooling', 'pilot', 'publish'];

function append(rec) {
  fs.mkdirSync(path.dirname(LOG), { recursive: true });
  fs.appendFileSync(LOG, JSON.stringify(rec) + '\n');
}

function flags(args) {
  const out = { rest: [] };
  for (let i = 0; i < args.length; i++) {
    if (args[i] === '--who') out.who = args[++i];
    else if (args[i] === '--note') out.note = args[++i];
    else if (args[i] === '--json') out.json = true;
    else if (args[i] === '--') { out.cmd = args.slice(i + 1); break; }
    else out.rest.push(args[i]);
  }
  return out;
}

function checkStage(video, stage) {
  const ok = video === '_setup' ? SETUP_STAGES : STAGES;
  if (!ok.includes(stage)) {
    console.error(`unknown stage "${stage}" for ${video}; use one of: ${ok.join(', ')}`);
    process.exit(2);
  }
}

function mark(video, stage, event, extra = {}) {
  const now = new Date();
  append({ t: now.toISOString(), ms: now.getTime(), video, stage, event, ...extra });
  return now.getTime();
}

/** Pairs the starts with the ends of one (video, stage, who) lane in the order written; an open start is reported. */
export function intervals(events) {
  const open = new Map();
  const done = [];
  for (const e of events) {
    const key = `${e.video}|${e.stage}|${e.who ?? ''}`;
    if (e.event === 'start') {
      if (!open.has(key)) open.set(key, []);
      open.get(key).push(e);
    } else if (e.event === 'end') {
      const s = open.get(key)?.pop();
      if (s) done.push({ video: e.video, stage: e.stage, who: e.who ?? null, from: s.ms, to: e.ms, ms: e.ms - s.ms, code: e.code ?? null, note: s.note ?? e.note ?? null });
    }
  }
  const dangling = [...open.values()].flat();
  return { done, dangling };
}

/** Length of the union of [from, to] spans: time during which at least one of them was running. */
export function unionMs(spans) {
  const s = spans.map((x) => [x.from, x.to]).sort((a, b) => a[0] - b[0]);
  let total = 0, curFrom = null, curTo = null;
  for (const [a, b] of s) {
    if (curTo === null || a > curTo) { if (curTo !== null) total += curTo - curFrom; curFrom = a; curTo = b; }
    else if (b > curTo) curTo = b;
  }
  if (curTo !== null) total += curTo - curFrom;
  return total;
}

export function readEvents(file = LOG) {
  if (!fs.existsSync(file)) return [];
  return fs.readFileSync(file, 'utf8').split('\n').filter(Boolean).map((l) => JSON.parse(l));
}

export function summarize(events) {
  const { done, dangling } = intervals(events);
  const videos = {};
  for (const d of done) {
    const v = (videos[d.video] ??= { stages: {}, spans: [] });
    const st = (v.stages[d.stage] ??= { runs: 0, sum_ms: 0, spans: [] });
    st.runs++; st.sum_ms += d.ms; st.spans.push(d);
    v.spans.push(d);
  }
  const out = {};
  for (const [id, v] of Object.entries(videos)) {
    const from = Math.min(...v.spans.map((s) => s.from)), to = Math.max(...v.spans.map((s) => s.to));
    out[id] = {
      first_start: new Date(from).toISOString(),
      last_end: new Date(to).toISOString(),
      lead_ms: to - from,                 // from the first start to the last end, waits included
      busy_ms: unionMs(v.spans),          // time when at least one stage of this video was running
      stages: Object.fromEntries(Object.entries(v.stages).map(([k, s]) => [k, { runs: s.runs, sum_ms: s.sum_ms, union_ms: unionMs(s.spans) }])),
    };
  }
  return { videos: out, dangling: dangling.map((d) => ({ video: d.video, stage: d.stage, who: d.who ?? null, since: d.t })) };
}

const fmt = (ms) => {
  const s = Math.round(ms / 1000);
  return s >= 3600 ? `${Math.floor(s / 3600)}h ${String(Math.floor((s % 3600) / 60)).padStart(2, '0')}m` : s >= 60 ? `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, '0')}s` : `${s}s`;
};

async function main() {
  const [cmd, ...args] = process.argv.slice(2);
  if (cmd === 'mark') {
    const f = flags(args);
    const [video, stage, event] = f.rest;
    if (!video || !stage || !['start', 'end'].includes(event)) { console.error('usage: mark <video> <stage> start|end [--who name] [--note text]'); process.exit(2); }
    checkStage(video, stage);
    mark(video, stage, event, { ...(f.who ? { who: f.who } : {}), ...(f.note ? { note: f.note } : {}) });
    return;
  }
  if (cmd === 'run') {
    const f = flags(args);
    const [video, stage] = f.rest;
    if (!video || !stage || !f.cmd?.length) { console.error('usage: run <video> <stage> [--who name] [--note text] -- <command ...>'); process.exit(2); }
    checkStage(video, stage);
    const extra = { ...(f.who ? { who: f.who } : {}), ...(f.note ? { note: f.note } : {}) };
    const t0 = mark(video, stage, 'start', { ...extra, cmd: f.cmd.join(' ').slice(0, 400) });
    const child = spawn(f.cmd[0], f.cmd.slice(1), { stdio: 'inherit' });
    const code = await new Promise((res) => { child.on('exit', (c, sig) => res(c ?? (sig ? 128 : 1))); child.on('error', () => res(127)); });
    const t1 = mark(video, stage, 'end', { ...extra, code });
    console.error(`[stopwatch] ${video} ${stage}: ${fmt(t1 - t0)} (exit ${code})`);
    process.exit(code);
  }
  if (cmd === 'report') {
    const f = flags(args);
    const sum = summarize(readEvents());
    if (f.json) { console.log(JSON.stringify(sum, null, 1)); return; }
    for (const [id, v] of Object.entries(sum.videos)) {
      console.log(`${id}: lead ${fmt(v.lead_ms)}, busy ${fmt(v.busy_ms)}`);
      for (const [k, s] of Object.entries(v.stages)) console.log(`   ${k.padEnd(8)} ${fmt(s.union_ms).padStart(8)}  (${s.runs} run${s.runs === 1 ? '' : 's'})`);
    }
    for (const d of sum.dangling) console.log(`OPEN: ${d.video} ${d.stage} since ${d.since}`);
    return;
  }
  console.error('usage: stopwatch.mjs mark|run|report ...');
  process.exit(2);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) await main();
