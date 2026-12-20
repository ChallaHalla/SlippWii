/* A simulated character select screen. No disc, game engine or real account. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "so_client.h"
#include "so_platform.h"
#include "so_exi.h"
#include "so_util.h"
#include "pc.h"

char __slippi_online_stack_addr, __slippi_online_stack_size;
char __slippi_online_rx_stack_addr, __slippi_online_rx_stack_size;
char __slippi_online_done_stack_addr, __slippi_online_done_stack_size;
char __slippi_online_test_stack_addr, __slippi_online_test_stack_size;
char __slippi_online_diag_stack_addr, __slippi_online_diag_stack_size;

/* The test binary's TCP and UDP adapters independently restrict destinations. */
int mac_lab_account(void)
{
	const SoConfig *cfg = so_client_config();
	const SoUser *user = so_client_user();
	char host[64], path[64];
	int secure;
	u16 port;
	return !strcmp(user->uid, "local-test-uid-p2") && !strcmp(user->play_key, "dummy-2") &&
		!strcmp(user->connect_code, "LAB#002") && cfg->local_port == 41102 &&
		!cfg->test_mm_addr && !cfg->selftest && !strcmp(cfg->user_path, SO_TEST_USER_PATH) &&
		so_mm_parse_url(cfg->mm_url, &secure, host, sizeof(host), &port, path, sizeof(path)) == 0 &&
		!secure && !strcmp(host, "127.0.0.1") && !strcmp(path, "/v1/queue");
}

static void command(const u8 *data, u32 len)
{
	so_exi_write(data, len);
	so_exi_after_ack();
}

/* P1 is the decider. Observe game setup over the real reliable channel.
 * No game is running on P2, so the driver supplies its selections. */
static int wait_step(u8 index, SoGamePrepStep *step)
{
	u32 start = so_time_ms();
	while (so_time_ms() - start < 12000) {
		u8 req[] = {0xC1, index}, reply[6];
		command(req, sizeof(req));
		u32 n = so_exi_read(reply, sizeof(reply));
		so_exi_after_ack();
		if (n != sizeof(reply) || reply[1])
			return 0;
		if (reply[0]) {
			*step = (SoGamePrepStep){index, reply[2], reply[3], {reply[4], reply[5]}};
			printf("lab: received step %u character %u stages %u %u\n",
				index, step->char_selection, step->stage_selections[0], step->stage_selections[1]);
			return 1;
		}
		so_sleep_us(16683);
	}
	printf("lab: missing step %u\n", index);
	return 0;
}

static void send_step(SoGamePrepStep step)
{
	u8 req[] = {0xC0, step.step_idx, step.char_selection, step.char_color_selection,
		    step.stage_selections[0], step.stage_selections[1]};
	command(req, sizeof(req));
	printf("lab: sent step %u character %u stages %u %u\n",
		step.step_idx, step.char_selection, step.stage_selections[0], step.stage_selections[1]);
}

/* Drive the EXI lockstep path with a scripted controller. Only Dolphin
 * emulates Melee, so there is no P2 state checksum to report. */
static int inputs(u8 delay, u8 stage)
{
	u32 frame = 1, start = so_time_ms(), changed = 0;
	u64 next = so_time_us();
	u8 previous[8] = {0};
	FILE *trace = fopen("buttons.csv", "w");
	if (!trace)
		return 1;
	fprintf(trace, "frame,p1_received,p2_sent,delay\n");
	while (frame <= 360 && so_time_ms() - start < 18000) {
		u8 tx[28] = {0xB0}, rx[559];
		so_put_u32(tx + 1, frame);
		tx[13] = delay;
		if (frame >= 150 && frame < 350 && frame % 60 < 4)
			tx[14] = 0x04; /* X */
		command(tx, sizeof(tx));
		u32 n = so_exi_read(rx, sizeof(rx));
		so_exi_after_ack();
		if (n != sizeof(rx) || rx[1] != 1 || rx[0] == 3)
			break;
		if (rx[0] != 2) {
			if ((rx[0] != 1 && rx[0] != 4) || so_get_u32(rx + 0x1A) != frame)
				break;
			if (memcmp(previous, rx + 0x2A, sizeof(previous))) {
				memcpy(previous, rx + 0x2A, sizeof(previous));
				changed++;
			}
			fprintf(trace, "%u,%u,%u,%u\n", frame, so_get_u16(rx + 0x2a), so_get_u16(tx + 14), delay);
			frame++;
		}
		next += SO_FRAME_US;
		u64 now = so_time_us();
		if (next > now)
			so_sleep_us((u32)(next - now));
		else
			next = now;
	}
	fclose(trace);
	printf("lab: %u input frames, %u opponent input changes\n", frame - 1, changed);
	if (frame != 361 || !changed)
		return 1;
	/* Probe the transition with a synthetic end report. The Dolphin bot
	 * is still in game one, so this only tests the client command gate. */
	u8 report[369] = {0xBD}, ban[] = {0xC0, 1, 0, 0, 31, 0};
	u8 stadium[15] = {0xBF, 0, 3, 1, 8, 0, 1, 2, 0};
	puts("lab: testing in-game rejection");
	command(ban, sizeof(ban));
	command(stadium, sizeof(stadium));
	so_put_u32(report + 2, 360);
	so_put_u32(report + 6, 1);
	report[14] = 1;
	report[15] = 2;
	report[16] = 0xff;
	so_put_u16(report + 0x47, stage);
	for (unsigned port = 0; port < 4; port++) {
		u8 *player = report + 0x15 + port * 9;
		u8 *info = report + 0x39 + port * 0x24;
		player[0] = port < 2 ? 0 : 3;
		player[1] = port;
		so_put_u32(player + 2, 0x41480000); /* 12.5 damage */
		info[0x60] = 8 + port;
		info[0x63] = port;
		info[0x62] = 4;
		so_put_u16(info + 0x70, 200 + port);
	}
	command(report, sizeof(report));
	puts("lab: testing post-game acceptance");
	command(ban, sizeof(ban));
	command(stadium, sizeof(stadium));
	/* Melee supplies two bytes of backing memory with a one-byte DMA.
	 * This probe stops early, so the end mode is abnormal. */
	u8 completion[] = {0xC2, 1};
	if (so_exi_request_size(completion[0]) != sizeof(completion))
		return 1;
	command(completion, 1);
	return 0;
}

static int start_game(u8 stage, u8 mario_color)
{
	u8 overwrite[15] = {0xBF, 0, stage, 1, 8, mario_color, 1, 2, 0};
	u8 poll = 0xB3, state[1030];
	/* Check partial overwrites independently of the original picks.
	 * A malformed command must leave the existing choice intact. */
	u8 probe[15] = {0xBF, 0, 2, 0, 0, 0, 1, 9, 1};
	command(probe, sizeof(probe));
	command(overwrite, sizeof(overwrite) - 1);
	command(&poll, 1);
	u32 size = so_exi_read(state, sizeof(state));
	so_exi_after_ack();
	const u8 *b = state + 0x256;
	if (size != sizeof(state) || so_get_u16(b + 0x0e) != 2 ||
	    b[0x60] != 8 || b[0x84] != 9 || b[0x87] != 1)
		return 1;
	command(overwrite, sizeof(overwrite));
	for (int i = 0; i < 2; i++) {
		command(&poll, 1);
		u32 n = so_exi_read(state, sizeof(state));
		so_exi_after_ack();
		const u8 *block = state + 0x256;
		if (n != sizeof(state) || state[0] != 4 || !state[1] || !state[2] ||
		    so_get_u16(block + 0x0e) != stage || block[0x60] != 8 ||
		    block[0x63] != mario_color || block[0x84] != 2 || block[0x87] != 0)
			return 1;
	}
	printf("lab: final EXI stage %u characters 8 2 colors %u 0 seed %u\n",
		stage, mario_color, so_get_u32(state + 5));
	u8 status[] = {0xC4, 20};
	command(status, sizeof(status));
	return inputs(state[9], stage);
}

static int strikes(void)
{
	SoGamePrepStep remote;
	if (!wait_step(0, &remote) || remote.char_selection != 8)
		return 1;
	u8 mario_color = remote.char_color_selection;
	send_step((SoGamePrepStep){1, 2, 0, {0, 0}});
	if (!wait_step(2, &remote))
		return 1;
	/* The five starters shown by Dolphin 3.7.0. The match reply's
	 * random stage pool differs from this game setup screen. */
	static const u8 starters[] = {8, 31, 2, 28, 32};
	u8 remaining[5];
	int n = 0;
	for (int i = 0; i < 5; i++)
		if (starters[i] != remote.stage_selections[0])
			remaining[n++] = starters[i];
	if (n != 4)
		return 1;
	if (getenv("SO_LAB_ALT_STRIKES")) {
		u8 swap = remaining[1];
		remaining[1] = remaining[3];
		remaining[3] = swap;
	}
	/* Give the screen capture a chance to see each side's turn. */
	so_sleep_us(2000000);
	send_step((SoGamePrepStep){3, 0, 0, {remaining[0], remaining[1]}});
	if (!wait_step(4, &remote))
		return 1;
	u8 last = remote.stage_selections[0];
	if (last != remaining[2] && last != remaining[3])
		return 1;
	printf("lab: four distinct strikes, remaining stage %u\n", last == remaining[2] ? remaining[3] : remaining[2]);
	return start_game(last == remaining[2] ? remaining[3] : remaining[2], mario_color);
}

int main(int argc, char **argv)
{
	if (argc != 3 || (strcmp(argv[2], "ranked") && strcmp(argv[2], "unranked")))
		return 2;
	setvbuf(stdout, NULL, _IONBF, 0);
	so_pc_set_data_dir(argv[1]);
	if (so_client_init() < 0 || !mac_lab_account()) {
		puts("lab: refused unexpected account or server");
		return 1;
	}
	u8 mode = !strcmp(argv[2], "ranked") ? SO_MODE_RANKED : SO_MODE_UNRANKED;
	/* Like SlippiCSS, request the profile before matchmaking. */
	if (mode == SO_MODE_RANKED) {
		const u8 expected[16] = {1, 1, 8, 0x44, 0xc1, 0xc0, 0, 0, 0, 0, 20};
		u8 request = 0xe3, rank[16];
		command(&request, 1);
		so_exi_read(rank, sizeof(rank));
		so_exi_after_ack();
		if (memcmp(rank, expected, sizeof(rank))) {
			puts("lab: invalid sample rank response");
			return 1;
		}
		puts("lab: sample rank Gold 2, rating 1550, no changes");
	}
	u8 lock[] = {0xB5, 0, 2, 0, 1, 0, 0, 3, mode, 0}; /* Fox */
	u8 search[20] = {0xB4, mode}, poll = 0xB3, state[1030];
	command(lock, sizeof(lock));
	command(search, sizeof(search));
	u32 start = so_time_ms();
	while (so_time_ms() - start < 30000) {
		so_sleep_us(16683);
		command(&poll, 1);
		so_exi_read(state, sizeof(state));
		so_exi_after_ack();
		if (state[0] == 5 || state[0] == 6)
			break;
		if (state[0] != 4 || !state[1] || !state[2])
			continue;
		const char *id = mode == SO_MODE_RANKED ? "mode.ranked-lab-1" : "mode.unranked-lab-1";
		if (state[3] != 1 || state[4] != 0 || strncmp((char *)state + 0x38e, id, 51))
			break;
		printf("lab: EXI ready P2 vs P1 %s\n", id);
		if (mode == SO_MODE_RANKED) {
			u8 status[] = {0xC4, 10};
			command(status, sizeof(status));
			return strikes();
		}
		/* Leave time to capture the real opponent's game setup screen. */
		so_sleep_us(3000000);
		return 0;
	}
	puts("lab: no matching EXI ready response");
	return 1;
}
