#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
out="$PWD/build/wii-lab"
case "${2:-}" in
    --production) out="$out/production" ;;
    --production-async-css) out="$out/production" ;;
    --report-tls|--async-css) out="$out/report-tls" ;;
    --transport) out="$out/transport" ;;
    --latency) out="$out/latency" ;;
    "") ;;
    *) echo "Usage: $0 MAC_IP [--latency|--transport|--report-tls|--async-css|--production|--production-async-css]" >&2; exit 2 ;;
esac
mkdir -p "$out"
: "${1:?pass the Mac LAN IPv4 address}"
old="${SLIPPWII_TOOLCHAIN:-$PWD/../SlippWii/.toolchain}"
test -f "$old/replay-libogc/lib/wii/libogc.a"
docker run --rm --network none --platform linux/amd64 \
    -v "$PWD/Nintendont:/src/Nintendont:ro" -v "$PWD/tools:/src/tools:ro" \
    -v "$PWD/slippi-ssbm-asm:/src/slippi-ssbm-asm:ro" \
    -v "$PWD/slippi-ssbm-asm-next:/src/slippi-ssbm-asm-next:ro" \
    -v "$old/replay-libogc/include:/opt/devkitpro/libogc/include:ro" \
    -v "$old/replay-libogc/lib:/opt/devkitpro/libogc/lib:ro" \
    -v "$old/replay-ppc-rules/wii_rules:/opt/devkitpro/devkitPPC/wii_rules:ro" \
    -v "$old/replay-ppc-rules/base_rules:/opt/devkitpro/devkitPPC/base_rules:ro" \
    -v "$old/replay-ppc-rules/base_tools:/opt/devkitpro/devkitPPC/base_tools:ro" \
    -v "$out:/out" nikhilnarayana/devkitpro-slippi:7 sh /src/tools/sweep/wii_lab_build.sh "$1" "${2:-}"
