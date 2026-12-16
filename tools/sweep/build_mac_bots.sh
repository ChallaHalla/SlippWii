#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
mkdir -p build/mac/bots
docker run --rm --network none --platform linux/amd64 -v "$PWD/tools:/src:ro" -v "$PWD/build/mac/bots:/out" nikhilnarayana/devkitpro-slippi:9 sh -ec '
cp -R /src /tmp/tools; cd /tmp/tools
sed -i "s@powerpc-eabi-{name}.exe@powerpc-eabi-{name}@;s@str(BIN /@str(Path(\"/opt/devkitpro/devkitPPC/bin\") /@" pic_code.py
# Only the isolated Dolphin lab bot treats menu index zero as Ranked.
sed -i "s/b->mode ? b->mode : 2;/b->mode;/" sweep/autoplay/autoplay.c
sed -i "/} else if (major == 8 && minor == 1) {/i\\
    } else if (major == 8 \&\& minor > 3) {\\
        if (b->polls % 24 < 4) o.button = B_A;\\
        if ((b->polls + 12) % 72 < 4) o.sx = 100;" sweep/autoplay/autoplay.c
for i in 1 2; do
echo "{\"rounds\":[[$i,255]],\"mode\":1,\"seed\":$i}" >/tmp/plan.json
python3 sweep/build_autoplay.py --plan /tmp/plan.json --out /out/unranked$i
sed -i "s/mode\":1/mode\":0/" /tmp/plan.json
python3 sweep/build_autoplay.py --plan /tmp/plan.json --out /out/ranked$i
done
echo "{\"rounds\":[[1,255]],\"mode\":1,\"seed\":1,\"idle_rounds\":1}" >/tmp/plan.json
python3 sweep/build_autoplay.py --plan /tmp/plan.json --out /out/idle1'
