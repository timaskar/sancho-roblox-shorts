#!/bin/bash
# Prepares the inputs of the device benchmarks: two engine checkouts at the commits the old machines ran, and the
# inputs of the town and costume tests exactly as they were committed on the days of the old measurements.
#
#   ENGINE_REPO   a clone of https://github.com/Luckyguybiz/sancho-engine (branch work/win)
#   STUDIO_REPO   a clone of https://github.com/Luckyguybiz/maizen-animation-studio (branch main)
#   BENCH         an empty work folder (worktrees, inputs and results go here)
#   PYTHON        a Python 3 with Pillow (the studio's town-lib-extras.py needs it)
#
# Nothing here is published by this repository: the studio's skins and block textures are third-party material and
# stay inside your own clone of the studio repository.
set -euo pipefail
: "${ENGINE_REPO:?}" "${STUDIO_REPO:?}" "${BENCH:?}"
PYTHON="${PYTHON:-python3}"
mkdir -p "$BENCH"

# engine at the commit of the old Mac's night (26.11.2026) and at the commit of the PC's town test (24.11.2026)
for c in c59db8b 9d2d6b3; do
  [ -d "$BENCH/engine-$c" ] || git -C "$ENGINE_REPO" worktree add --detach "$BENCH/engine-$c" "$c"
  (cd "$BENCH/engine-$c" && npm ci --no-audit --no-fund)
done

# town test: world, tour, views and skins as committed with the PC's logs (studio commit d4645616)
mkdir -p "$BENCH/town-pc/world" "$BENCH/town-pc/skins" "$BENCH/town-pc/out"
git -C "$STUDIO_REPO" show d4645616:series/world/town.json > "$BENCH/town-pc/world/town.json"
git -C "$STUDIO_REPO" show d4645616:series/tests/town/tour.json > "$BENCH/town-pc/tour.json"
git -C "$STUDIO_REPO" show d4645616:series/tests/town/views.json > "$BENCH/town-pc/views.json"
git -C "$STUDIO_REPO" archive d4645616 series/skins | tar -x -C "$BENCH/town-pc/skins" --strip-components=2

# the library the stills and the tour are drawn from: built once, then the studio's extras (poses, fonts) are added,
# without them the plan stops on "unknown pose stand_neutral"
(cd "$BENCH/engine-9d2d6b3" && node --no-warnings packages/assets/src/cli-blocky.ts --scene "$BENCH/town-pc/world/town.json" \
  --out "$BENCH/town-pc/lib" --textures "$STUDIO_REPO/series/ep2-beach/textures/block" --skins "$BENCH/town-pc/skins" --look reference > "$BENCH/town-pc/build.log")
"$PYTHON" -I "$STUDIO_REPO/series/tools/town-lib-extras.py" "$STUDIO_REPO/series/tools/town-lib-extras" "$BENCH/town-pc/lib"

# costume test: tool and skins as committed 14 minutes after the old Mac's run (studio commit af74d42b)
mkdir -p "$BENCH/costume-src" "$BENCH/costume-test"
git -C "$STUDIO_REPO" archive af74d42b series/ep3-wolves/tools series/ep3-wolves/skins | tar -x -C "$BENCH/costume-src"
"$PYTHON" -I "$BENCH/costume-src/series/ep3-wolves/tools/costume-test.py" "$BENCH/costume-test"
echo "ready: $BENCH"
