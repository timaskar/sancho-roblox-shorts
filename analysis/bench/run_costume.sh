#!/bin/bash
# The costume test of the studio's video 3. On the old Mac (M1 Pro, 16 GB) the studio's night log of 26.11.2026
# (studio/night/mac-ep3-wolves.md, 02:37) says: trial library 8.9 MB, "10 кадров за 3,5 с" (render-blocky --stills,
# through the studio's queue, which on a Mac only lowers the priority). The tool as committed 14 minutes later
# (af74d42b, 02:51) draws 11 stills; that version runs here, on the same engine commit (c59db8b), once with all 11
# stills and once with the first 10.
# usage: BENCH=<work folder> STUDIO_REPO=<studio clone> run_costume.sh <results dir> [runs]
set -u
: "${BENCH:?}" "${STUDIO_REPO:?}"
B="$BENCH"; M="$STUDIO_REPO"
S="$B/costume-src/series/ep3-wolves"
O="$B/costume-test"
OUT="$1"; RUNS="${2:-4}"
[ -d /opt/homebrew/opt/ffmpeg-full/bin ] && export PATH="/opt/homebrew/opt/ffmpeg-full/bin:$PATH"
unset SANCHO_LIBRARY SANCHO_ACCEPTANCE
mkdir -p "$OUT"
cd "$B/engine-c59db8b" || exit 1
now() { node -e 'process.stdout.write(String(performance.timeOrigin + performance.now()))'; }
secs() { node -e "process.stdout.write(((($2)-($1))/1000).toFixed(2))"; }
load() { uptime | sed -E 's/.*load averages?: //'; }
AT=1@0.5,2@0.5,3@0.5,4@0.5,5@0.5,6@0.5,7@0.5,8@0.5,9@0.5,10@0.5,11@0.5
AT10=1@0.5,2@0.5,3@0.5,4@0.5,5@0.5,6@0.5,7@0.5,8@0.5,9@0.5,10@0.5

for i in $(seq 1 "$RUNS"); do
  rm -rf "$O/lib"
  l=$(load); t0=$(now)
  node --no-warnings packages/assets/src/cli-blocky.ts --scene "$O/world.json" --out "$O/lib" \
    --textures "$M/series/ep2-beach/textures/block" --from "$M/series/ep2-beach/base-lib" --skins "$S/skins" --look reference > "$OUT/lib-run$i.txt" 2>&1; code=$?
  t1=$(now)
  echo "costume library run $i: $(secs $t0 $t1) s, exit $code, size $(du -sh "$O/lib" | cut -f1), load $l" | tee -a "$OUT/summary.txt"
done

for n in 11 10; do
  at=$AT; [ $n = 10 ] && at=$AT10
  for i in $(seq 1 "$RUNS"); do
    rm -rf "$O/stills-$n-$i"
    l=$(load); t0=$(now)
    node --no-warnings packages/backends/own/tools/render-blocky.ts "$O/plan.json" "$O/test.mp4" --lib "$O/lib" \
      --stills "$O/stills-$n-$i" --at $at --no-audio > "$OUT/stills-$n-run$i.txt" 2>&1; code=$?
    t1=$(now)
    echo "costume stills ($n) run $i: $(secs $t0 $t1) s, exit $code, files $(ls "$O/stills-$n-$i" 2>/dev/null | wc -l | tr -d ' '), load $l" | tee -a "$OUT/summary.txt"
  done
done
