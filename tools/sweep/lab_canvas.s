# Lab only, at 803a5b20. GameSetup requests font 0, canvas 0 with
# no registered canvas. Supply zero object and render parameters for
# this lookup only. The routine reads bytes 8..15 and copies them.
lwz 28,-0x3d24(13)
cmpwi 28,0
bne done
cmpwi 31,0
bne done
cmpwi 4,0
bne done
lis 12,0x8048
lbz 0,-0x62d0(12)
cmpwi 0,8
bne done
lbz 0,-0x62cd(12)
cmpwi 0,5
bne done
mflr 12
bl canvas
.long 0,0,0,0
canvas:
mflr 28
mtlr 12
done:
nop
