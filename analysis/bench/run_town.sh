#!/bin/bash
# The town benchmark: the same inputs and the same engine commit (9d2d6b3) as the Windows PC (i5-13600K, RTX 3060 Ti)
# ran on 24.11.2026 (its logs are in the studio repository at commit d4645616, series/tests/town/{build,render,tour}.log):
#   L: library build of the town (740 271 blocks, 1 190 672 quads)                 PC: 25 s
#   S: one page, 1280x720, eight stills then 40 frames in a row, --timing            PC: first frame 3460 ms, median 108.4 ms, real 12.353 s
#   T: the 9.5 s tour (285 frames, 3 shots), draft, cold cache                       PC: 3 pages, wall 22 s, 77.3 ms per drawn frame, real 25.003 s
# usage: BENCH=<work folder> STUDIO_REPO=<studio clone> run_town.sh <results dir> [runs]
set -u
: "${BENCH:?}" "${STUDIO_REPO:?}"
B="$BENCH"; M="$STUDIO_REPO"
OUT="$1"; RUNS="${2:-3}"
[ -d /opt/homebrew/opt/ffmpeg-full/bin ] && export PATH="/opt/homebrew/opt/ffmpeg-full/bin:$PATH"
unset SANCHO_LIBRARY SANCHO_ACCEPTANCE
mkdir -p "$OUT"
cd "$B/engine-9d2d6b3" || exit 1
now() { node -e 'process.stdout.write(String(performance.timeOrigin + performance.now()))'; }
secs() { node -e "process.stdout.write(((($2)-($1))/1000).toFixed(2))"; }
load() { uptime | sed -E 's/.*load averages?: //'; }

for i in $(seq 1 "$RUNS"); do
  rm -rf "$B/town-pc/lib-bench"
  l=$(load); t0=$(now)
  node --no-warnings packages/assets/src/cli-blocky.ts --scene "$B/town-pc/world/town.json" --out "$B/town-pc/lib-bench" \
    --textures "$M/series/ep2-beach/textures/block" --skins "$B/town-pc/skins" --look reference > "$OUT/L-run$i.txt" 2>&1; code=$?
  t1=$(now)
  echo "L run $i: $(secs $t0 $t1) s, exit $code, load $l" | tee -a "$OUT/summary.txt"
done
rm -rf "$B/town-pc/lib-bench"

for i in $(seq 1 "$RUNS"); do
  rm -rf "$B/town-pc/out/stills-$i"
  l=$(load); t0=$(now)
  node --no-warnings packages/backends/own/tools/render-blocky.ts "$B/town-pc/views.json" "$B/town-pc/out/views.mp4" \
    --lib "$B/town-pc/lib" --stills "$B/town-pc/out/stills-$i" --timing > "$OUT/S-run$i.txt" 2>&1; code=$?
  t1=$(now)
  first=$(grep -o 'кадр [0-9]* мс (GPU [0-9]*, сцена [0-9]*' "$OUT/S-run$i.txt" | head -1)
  med=$(grep -o 'медиана [0-9.]* мс на кадр ([0-9.]* к/с на одной странице), [0-9x]*' "$OUT/S-run$i.txt" | tail -1)
  echo "S run $i: $(secs $t0 $t1) s, exit $code, first: $first; $med, load $l" | tee -a "$OUT/summary.txt"
done

for w in default 3; do
  for i in $(seq 1 "$RUNS"); do
    rm -rf "$B/town-pc/cache-bench"
    extra=""; [ "$w" != default ] && extra="--workers $w"
    l=$(load); t0=$(now)
    SANCHO_SEGMENTS="$B/town-pc/cache-bench/segments" node --no-warnings packages/backends/own/tools/render-blocky.ts \
      "$B/town-pc/tour.json" "$B/town-pc/out/town-tour-$w-$i.mp4" --lib "$B/town-pc/lib" $extra > "$OUT/T-$w-run$i.txt" 2>&1; code=$?
    t1=$(now)
    rep=$(node -e '
      const s = require("fs").readFileSync(process.argv[1], "utf8"); const i = s.lastIndexOf("\n{"); let r = {};
      try { r = JSON.parse(s.slice(i + 1, s.lastIndexOf("}") + 1)); } catch (e) { r = { error: String(e) }; }
      console.log(["frames", "codec", "quality", "workers", "wallSeconds", "msPerDrawnFrame", "framesPerSecond", "cached", "drawn", "error"].filter((k) => r[k] !== undefined).map((k) => k + "=" + r[k]).join(" "));
    ' "$OUT/T-$w-run$i.txt")
    echo "T ($w workers) run $i: $(secs $t0 $t1) s, exit $code, $rep, load $l" | tee -a "$OUT/summary.txt"
  done
done
# the same tour again with the segments kept: shows what the cache gives on a repeat
l=$(load); t0=$(now)
SANCHO_SEGMENTS="$B/town-pc/cache-bench/segments" node --no-warnings packages/backends/own/tools/render-blocky.ts \
  "$B/town-pc/tour.json" "$B/town-pc/out/town-tour-warm.mp4" --lib "$B/town-pc/lib" > "$OUT/T-warm.txt" 2>&1; code=$?
t1=$(now)
echo "T warm repeat: $(secs $t0 $t1) s, exit $code, load $l" | tee -a "$OUT/summary.txt"
rm -rf "$B/town-pc/cache-bench"
