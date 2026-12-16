/* Two independent netplay contexts. Include the implementation so the fixture
 * can switch its private singleton and deliver packets without an IOS socket. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include "../so_netplay.c"

static Netplay players[2];
static ENetPeer peers[2];
static ENetPacket packet;
static u8 wire[256];
static int pending;

ENetPacket *enet_packet_create(const void *data, size_t len, enet_uint32 flags)
{
	assert(!pending && len && len <= sizeof(wire));
	assert(flags == ENET_PACKET_FLAG_RELIABLE);
	memcpy(wire, data, len);
	packet.data = wire;
	packet.dataLength = len;
	return &packet;
}

int enet_peer_send(ENetPeer *peer, enet_uint8 channel, ENetPacket *p)
{
	assert(peer == &peers[1 - np->local_idx] && channel == 0 && p == &packet);
	pending = 1;
	return 0;
}

void enet_packet_destroy(ENetPacket *p) { abort(); }
void enet_host_flush(ENetHost *host) {}

static void deliver(u8 type)
{
	int from = np->local_idx;
	assert(pending && wire[0] == type);
	pending = 0;
	np = &players[1 - from];
	on_data(wire, packet.dataLength, &peers[from], 0);
}

static void pair_players(void)
{
	memset(players, 0, sizeof(players));
	for (int i = 0; i < 2; i++) {
		SoConfig config = { .app_version = SO_APP_VERSION_DEFAULT };
		SoUser user = { .uid = "a", .play_key = "dummy" };
		SoSearch search = { .mode = SO_MODE_RANKED };
		SoStun stun = {0};
		SoMatchResult result;
		char msg[1024], error[128];
		user.uid[0] += i;
		assert(so_mm_build_join(msg, sizeof(msg), &config, &user, &search, "", 41000+i, &stun) > 0);
		assert(strstr(msg, "\"search\":{\"mode\":0,\"connectCode\":[]}"));
		/* A fixed response for each seat. Never read a real account or open a socket. */
		int n = snprintf(msg, sizeof(msg),
			"{\"type\":\"match\",\"matchId\":\"mode.ranked-local\",\"isHost\":%s,\"players\":["
			"{\"uid\":\"a\",\"port\":1,\"isLocalPlayer\":%s,\"ipAddress\":\"127.0.0.1:41000\"},"
			"{\"uid\":\"b\",\"port\":2,\"isLocalPlayer\":%s,\"ipAddress\":\"127.0.0.1:41001\"}],"
			"\"stages\":[3,8,31]}", i ? "false" : "true", i ? "false" : "true", i ? "true" : "false");
		assert(n > 0 && (size_t)n < sizeof(msg));
		assert(so_mm_parse_match_ws(msg, n, &result, error, sizeof(error)) == 0);
		assert(result.player_count == 2 && result.local_player_index == i);
		assert(!strcmp(result.match_id, "mode.ranked-local"));
		players[i].local_idx = result.local_player_index;
		players[i].remote_count = 1;
		players[i].server[0] = &peers[1-i];
	}
}

static void prep(int from, int step, int stage)
{
	SoGamePrepStep sent = {step, from ? 9 : 2, from, {stage, 0xff}}, got;
	np = &players[from];
	so_np_send_game_prep_step(&sent);
	assert(packet.dataLength == 6 && wire[1] == step && wire[4] == stage);
	deliver(0x85);
	assert(so_np_game_prep_results(step, &got) == 0);
	assert(!memcmp(&sent, &got, sizeof(sent)));
}


/* Paths the packet dispatcher links but the fixture must never take. */
void enet_peer_disconnect(ENetPeer *p, enet_uint32 reason) { abort(); }
void so_pf_want_char(int who, u8 character, u8 color) { abort(); }
void so_pf_want_stage(u16 stage) { abort(); }
void so_set_ppc_word(u32 addr, u32 value) { abort(); }

/* The mock scorer accepts a game once, after two matching reports. These
 * fixture rules are independent of Slippi's reporting service. */
typedef struct {
	int wins[2], games, disconnected;
} Set;

static int report(Set *set, int game, int a, int b)
{
	if (set->disconnected || set->wins[0] == 2 || set->wins[1] == 2 ||
	    game != set->games + 1 || a != b || a < 0 || a > 1)
		return 0;
	set->wins[a]++;
	set->games++;
	return 1;
}

static void play_set(const char *winners, int expected)
{
	Set set = {0};
	pair_players();
	for (int game = 1; *winners; game++, winners++) {
		int winner = *winners - '0';
		int pick = game == 1 ? 0 : 1 - (winners[-1] - '0');
		/* Sample selections, not a simulation of GameSetup.dat's rules. */
		prep(1 - pick, 0, 3);
		prep(pick, 1, game % 2 ? 8 : 31);
		for (int i = 0; i < 2; i++) {
			SoGamePrepStep old;
			np = &players[i];
			so_np_start_game();
			assert(so_np_game_prep_results(i == pick ? 0 : 1, &old) < 0);
		}
		assert(!report(&set, game, winner, 1 - winner));
		assert(report(&set, game, winner, winner));
		assert(!report(&set, game, winner, winner));
		if (getenv("SO_SET_TRACE"))
			printf("game %d %d %d %d %d %d\n", game, pick + 1, wire[4],
				winner + 1, set.wins[0], set.wins[1]);
	}
	assert(set.wins[expected] == 2 && set.wins[1-expected] == set.games - 2);
	assert(!report(&set, set.games + 1, 0, 0));
	printf("ok: simulated set %d-%d, %d games\n", set.wins[0], set.wins[1], set.games);
}

static void recovery(void)
{
	SoSyncedState state = {
		.match_id = "mode.ranked-local", .game_index = 2, .tiebreak_index = 1,
		.seconds_remaining = 301, .stocks_remaining = {1, 2}, .current_health = {37, 289}
	};
	SoGamePrepStep ignored;
	Set set = {0};
	pair_players();
	np = &players[0];
	const u8 short_step[] = {0x85, 0, 2, 0, 3};
	on_data(short_step, sizeof(short_step), &peers[1], 0);
	assert(so_np_game_prep_results(0, &ignored) < 0);
	for (int i = 0; i < 2; i++) {
		np = &players[i];
		so_np_send_synced_state(&state);
		np = &players[1-i];
		on_data(wire, packet.dataLength - 1, &peers[i], 0);
		assert(!so_np_remote_synced_state(0)->match_id[0]);
		np = &players[i];
		deliver(0x86);
		const SoSyncedState *got = so_np_remote_synced_state(0);
		assert(!strcmp(got->match_id, state.match_id));
		assert(got->game_index == 2 && got->tiebreak_index == 1 && got->seconds_remaining == 301);
		assert(!memcmp(got->stocks_remaining, state.stocks_remaining, sizeof(state.stocks_remaining)));
		assert(!memcmp(got->current_health, state.current_health, sizeof(state.current_health)));
	}
	assert(report(&set, 1, 0, 0));
	set.disconnected = 1;
	assert(!report(&set, 2, 0, 0) && set.games == 1 && set.wins[0] == 1);
	puts("ok: truncated packets ignored, state exchanged, mock scoring stopped on disconnect");
}

int main(void)
{
	play_set("00", 0);
	play_set("11", 1);
	play_set("010", 0);
	play_set("101", 1);
	play_set("100", 0);
	play_set("011", 1);
	recovery();
	return 0;
}
