# NTSC 1.02. The Lab's Ranked option still uses Slippi's own handler.
# It selects the mode and port, then calls mn_80229860 to change scene.
# Delay that call and resume it from the menu input function on a later frame.
# ISO.c owns the status at 0xD3003600. The menu owns the request at 0xD3003620.

.if ENTRY
	cmpwi	r3, 8			# requested scene: Slippi Online
	bne	9f
	lis	r5, 0x804A
	lbz	r6, 0x4F0(r5)		# active menu
	cmpwi	r6, 8
	bne	9f
	lhz	r6, 0x4F2(r5)		# highlighted option
	cmpwi	r6, 0			# Ranked
	bne	9f
	lis	r5, 0xD300
	lwz	r6, 0x3600(r5)
	cmpwi	r6, 1			# pending background read
	bne	8f
	stw	r6, 0x3620(r5)
	blr
8:
	cmpwi	r6, 3			# failed: stay on the menu
	beqlr
9:
	mflr	r0			# replaced instruction at 0x80229860
.else
	lis	r5, 0xD300
	lwz	r6, 0x3620(r5)
	cmpwi	r6, 0
	beqlr
	li	r6, 0
	lis	r7, 0x804A
	lbz	r8, 0x4F0(r7)
	cmpwi	r8, 8
	bne	8f
	lhz	r8, 0x4F2(r7)
	cmpwi	r8, 0
	bne	8f
	cmpwi	r3, 0			# give fresh input priority, including Back
	bne	8f
	lwz	r8, 0x3600(r5)
	cmpwi	r8, 1
	beqlr
	stw	r6, 0x3620(r5)
	cmpwi	r8, 2			# enter only after the full file was read
	bnelr
	stwu	r1, -0x10(r1)
	mflr	r0
	stw	r0, 0x14(r1)
	li	r3, 8
	lis	r12, 0x8022
	ori	r12, r12, 0x9860
	mtctr	r12
	bctrl
	lwz	r0, 0x14(r1)
	mtlr	r0
	addi	r1, r1, 0x10
	li	r3, 0
	blr
8:
	stw	r6, 0x3620(r5)
	blr				# replaced instruction at 0x8022985C
.endif
