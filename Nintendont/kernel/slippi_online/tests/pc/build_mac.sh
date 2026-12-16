#!/bin/sh
# Compile SlippWii's kernel client as a loopback-only test peer.
set -eu
cd "$(dirname "$0")/../.."
root=$(cd ../../.. && pwd)
lib="$root/build/bearssl/host/libbearssl.a"
if ! test -s "$lib"; then
    python3 "$root/tools/build_bearssl.py" --host --cc clang --ar ar
fi
mkdir -p "$root/build/mac"
clang -std=gnu99 -O1 -g -Wall -Wno-unused-parameter -DENET_IOS -DSO_MAC_LOBBY \
    -Itests/pc -Itests/shim -I. -Ienet/include -I../../loader/extlibs/include \
    tests/pc/mac_peer.c tests/pc/so_*_win32.c \
    so_tls.c so_ws.c so_ws_frame.c so_stun.c so_stun_io.c so_suggest.c so_mm_ws.c \
    so_util.c so_alloc.c so_json.c so_config.c so_pads.c so_mm_msg.c so_mm.c \
    so_netplay.c so_client.c so_selftest.c so_diag.c so_exi.c so_text.c so_files.c \
    so_logfile.c so_mq.c enet/*.c "$lib" -o "$root/build/mac/slippwii-peer"
