#!/bin/sh
# Host-only packet tests. Link only the parts of the kernel used by the fixture.
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
case $(uname -s) in
  Darwin) strip=-Wl,-dead_strip ;;
  *) strip=-Wl,--gc-sections ;;
esac
${CC:-cc} -std=gnu99 -O1 -g -Wall -Wextra -Werror -Wno-unused-parameter \
    -ffunction-sections -fdata-sections "$strip" -DENET_IOS \
    -Itests/shim -Itests -I. -Ienet/include \
    tests/local_set.c tests/host_platform.c so_util.c so_json.c so_mm_msg.c \
    so_pads.c so_stun.c so_suggest.c -o "$tmp/local_set"
"$tmp/local_set"
