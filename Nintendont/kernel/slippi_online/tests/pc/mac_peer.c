/* A simulated character select screen. No disc, game engine or real account. */
#include <stdio.h>
#include <string.h>
#include "so_client.h"
#include "so_platform.h"
#include "so_exi.h"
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
		so_client_lock();
		int ok = so_np_game_prep_results(index, step) == 0;
		so_client_unlock();
		if (ok) {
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
	so_client_lock();
	so_np_send_game_prep_step(&step);
	so_client_unlock();
	printf("lab: sent step %u character %u stages %u %u\n",
		step.step_idx, step.char_selection, step.stage_selections[0], step.stage_selections[1]);
}

static int strikes(void)
{
	SoGamePrepStep remote;
	if (!wait_step(0, &remote) || remote.char_selection != 8)
		return 1;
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
	/* Give the screen capture a chance to see each side's turn. */
	so_sleep_us(2000000);
	send_step((SoGamePrepStep){3, 0, 0, {remaining[0], remaining[1]}});
	if (!wait_step(4, &remote))
		return 1;
	u8 last = remote.stage_selections[0];
	if (last != remaining[2] && last != remaining[3])
		return 1;
	printf("lab: four distinct strikes, remaining stage %u\n", last == remaining[2] ? remaining[3] : remaining[2]);
	so_sleep_us(3000000);
	return 0;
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
		if (mode == SO_MODE_RANKED)
			return strikes();
		/* Leave time to capture the real opponent's game setup screen. */
		so_sleep_us(3000000);
		return 0;
	}
	puts("lab: no matching EXI ready response");
	return 1;
}
