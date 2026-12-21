#!/bin/sh
# Runs inside a network-disabled devkitPro container. Only the output is mounted writable.
set -eu
mkdir /work
cd /work
cp -R /src/Nintendont /src/tools .
ln -s /src/slippi-ssbm-asm .
ln -s /src/slippi-ssbm-asm-next .
export PATH=$DEVKITPPC/bin:$DEVKITARM/bin:$PATH
for target in devkitARM devkitPPC; do
    d=".toolchain/opt/devkitpro/$target/bin"; mkdir -p "$d"
    for tool in /opt/devkitpro/$target/bin/*; do ln -s "$tool" "$d/$(basename "$tool").exe"; done
done
sed -i 's/-m32 -s -Os -static/-s -Os/' Nintendont/kernel/bin2h/Makefile
python3 tools/sweep/wii_lab_stage.py "$1" "${2:-}"
if [ "${2:-}" = --transport ]; then
    python3 tools/manual/stage_transport.py
fi
powerpc-eabi-as -mgekko tools/sweep/lab_canvas.s -o /tmp/canvas.o
powerpc-eabi-objcopy -O binary -j .text /tmp/canvas.o /out/canvas.bin
powerpc-eabi-as -mgekko tools/sweep/lab_counterpick.s -o /tmp/counterpick.o
powerpc-eabi-objcopy -O binary -j .text /tmp/counterpick.o /out/counterpick.bin
python3 tools/check_exi_layout.py
if [ "${2:-}" = --production-async-css ]; then
    python3 tools/build_online_boot.py --show-ranked --async-ranked-css --ranked-stage-flush
elif [ "${2:-}" = --production ]; then
    python3 tools/build_online_boot.py --show-ranked --ranked-stage-flush
elif [ "${2:-}" = --latency ]; then
    python3 tools/build_online_boot.py --show-ranked --latency --no-ping-display
elif [ "${2:-}" = --async-css ]; then
    python3 tools/build_online_boot.py --show-ranked --async-ranked-css
else
    python3 tools/build_online_boot.py --show-ranked
fi
make -C Nintendont -j1 GIT_VERSION=lab
python3 tools/check_kernel_memcpy.py Nintendont/kernel/kernel.elf
bss() {
    python3 -c "import struct; print(struct.unpack_from('>I',open('Nintendont/loader/loader.dol','rb').read(),0xd8)[0]%1024)"
}
if [ "$(bss)" = 96 ]; then
    head -c 32 /dev/zero > Nintendont/loader/data/zz_pad.bin
    make -C Nintendont/loader -j1 GIT_VERSION=lab
fi
test "$(bss)" != 96
cp Nintendont/kernel/kernel.elf Nintendont/kernel/gecko/g_online_boot.bin /out/
cp Nintendont/loader/loader.dol /out/boot.dol
sha256sum /out/boot.dol
printf "%s
" "$1" > /out/mac-ip.txt
