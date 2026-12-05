#!/bin/bash
# Benchmarks A and B, same engine commit the old Mac (M1 Pro, 16 GB) ran on 26.11.2026 (c59db8b):
#   A: bash install.sh  (node check, npm ci, render self-test)        M1 Pro: 7.2 s total, test scene frame 7 ms
#   B: the five engine test files with --test-concurrency=2           M1 Pro: 30 tests, 7.3 s
# usage: BENCH=<work folder> run_ab.sh <results dir> [runs]
set -u
: "${BENCH:?}"
OUT="$1"; RUNS="${2:-5}"
[ -d /opt/homebrew/opt/ffmpeg-full/bin ] && export PATH="/opt/homebrew/opt/ffmpeg-full/bin:$PATH"
unset SANCHO_LIBRARY SANCHO_ACCEPTANCE
mkdir -p "$OUT"
cd "$BENCH/engine-c59db8b" || exit 1
now() { node -e 'process.stdout.write(String(performance.timeOrigin + performance.now()))'; }
for i in $(seq 1 "$RUNS"); do
  load=$(uptime | sed -E 's/.*load averages?: //')
  t0=$(now)
  bash install.sh > "$OUT/A-run$i.txt" 2>&1; code=$?
  t1=$(now)
  frame=$(grep -o 'кадр [0-9]* мс' "$OUT/A-run$i.txt" | head -1)
  node -e "console.log('A run $i: ' + ((($t1)-($t0))/1000).toFixed(2) + ' s, exit $code, $frame, load $load')" | tee -a "$OUT/summary.txt"
done
for i in $(seq 1 "$RUNS"); do
  load=$(uptime | sed -E 's/.*load averages?: //')
  t0=$(now)
  node --test --test-concurrency=2 packages/platform/test/platform.test.ts tests/regressions/no-system-programs.test.ts tests/regressions/render-blocky.test.ts tests/regressions/render-cache-key.test.ts tests/regressions/render-frames.test.ts > "$OUT/B-run$i.txt" 2>&1; code=$?
  t1=$(now)
  tail=$(grep -E '^ℹ (tests|pass|fail|skipped|duration_ms)' "$OUT/B-run$i.txt" | tr '\n' ' ')
  node -e "console.log('B run $i: ' + ((($t1)-($t0))/1000).toFixed(2) + ' s, exit $code, $tail, load $load')" | tee -a "$OUT/summary.txt"
done
