#!/bin/sh
# Build only. The binary requires an explicit production flag to connect.
set -eu
cd "$(dirname "$0")/../.."
root="$PWD"
lib="$root/build/bearssl/host/libbearssl.a"
test -s "$lib" || python3 tools/build_bearssl.py --host --cc clang --ar ar
mkdir -p build/mac
cd Nintendont/kernel/slippi_online
clang -std=gnu99 -O2 -Wall -Wextra -Werror -Itests/shim -I. -I../../loader/extlibs/include \
    "$root/tools/manual/slippi_transport.c" so_tls.c so_ws.c so_ws_frame.c so_util.c \
    "$lib" -o "$root/build/mac/slippi-transport"
