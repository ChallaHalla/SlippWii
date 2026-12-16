# GameSetup.dat, Slippi 3.7.0, file offset 0x66b4. The original loop
# zeroes five stack slots and then overwrites each one. Use those
# instructions to check both links before reading the icon's stage.
# Missing entries get -1, the same sentinel the strike pass ignores.
mr 30,3
nop
loop:
lwz 9,0(24)
slwi 10,31,2
addi 31,31,1
add 9,9,10
lwz 9,0x6c(9)
li 3,-1
cmpwi 9,0
beq store
lwz 9,0x20(9)
cmpwi 9,0
beq store
lwz 3,0x14(9)
# Preserve the relative call to the stage ID lookup in its original slot.
.long 0x4bfffef9
store:
cmpwi 31,5
stwu 3,4(25)
bne loop
