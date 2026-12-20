#include "so_ranked_report.h"
#include "so_json.h"
#include "so_util.h"
#include "string.h"

static void text(SoJsonWriter *w, const char *name, const char *value)
{
	so_jw_key(w, name);
	so_jw_string(w, value);
}

static void number(SoJsonWriter *w, const char *name, long value)
{
	so_jw_key(w, name);
	so_jw_long(w, value);
}

static void begin(SoJsonWriter *w, char *out, int capacity, const char *query,
	const SoUser *user, const SoMatchResult *match)
{
	so_jw_init(w, out, capacity);
	so_jw_object_begin(w);
	text(w, "query", query);
	so_jw_key(w, "variables");
	so_jw_object_begin(w);
	so_jw_key(w, "report");
	so_jw_object_begin(w);
	text(w, "fbUid", user->uid);
	text(w, "playKey", user->play_key);
	text(w, "matchId", match->match_id);
}

static int finish(SoJsonWriter *w)
{
	so_jw_object_end(w);
	so_jw_object_end(w);
	so_jw_object_end(w);
	return so_jw_finish(w);
}

static int context_ok(const SoUser *user, const SoMatchResult *match)
{
	if (!user->uid[0] || !user->play_key[0] || match->player_count != 2)
		return 0;
	for (const char *p = match->match_id; *p; p++)
		if (!strncmp(p, "mode.ranked", sizeof("mode.ranked") - 1))
			return 1;
	return 0;
}

/* Convert nonnegative binary32 damage into millionths. The bound keeps
 * the shifts and eventual decimal conversion in range on the Wii. */
static int damage_scaled(u32 bits, u64 *out)
{
	if ((bits & 0x7fffffff) == 0) {
		*out = 0;
		return 0;
	}
	if (bits & 0x80000000 || bits >= 0x49800000)
		return -1;
	int shift = 150 - ((bits >> 23) & 255);
	u64 scaled = (u64)((bits & 0x7fffff) | 0x800000) * 1000000;
	*out = shift >= 64 ? 0 : (scaled + ((u64)1 << (shift - 1))) >> shift;
	return 0;
}

int so_ranked_game_body(char *out, int capacity, const SoUser *user,
	const SoMatchResult *match, const char *iso_hash, const u8 *p, u32 size)
{
	SoJsonWriter w;
	u64 damage[4];
	if (size != SO_RANKED_GAME_REPORT_SIZE || p[0] != 0xBD || p[1] != SO_MODE_RANKED
	    || !context_ok(user, match) || strlen(iso_hash) != 32
	    || !so_get_u32(p + 6))
		return -1;
	for (unsigned i = 0; i < 32; i++)
		if (!((iso_hash[i] >= '0' && iso_hash[i] <= '9')
		    || (iso_hash[i] >= 'a' && iso_hash[i] <= 'f')))
			return -1;
	for (unsigned i = 0; i < 4; i++)
		if (damage_scaled(so_get_u32(p + 0x17 + 9 * i), &damage[i]))
			return -1;

	begin(&w, out, capacity,
		"mutation ($report: OnlineGameReportInput!) { reportOnlineGame(report: $report) { success uploadUrl } }",
		user, match);
	number(&w, "mode", p[1]);
	text(&w, "isoHash", iso_hash);
	number(&w, "gameDurationFrames", so_get_u32(p + 2));
	number(&w, "gameIndex", so_get_u32(p + 6));
	number(&w, "tiebreakIndex", so_get_u32(p + 10));
	number(&w, "winnerIdx", (s8)p[14]);
	number(&w, "gameEndMethod", p[15]);
	number(&w, "lrasInitiator", (s8)p[16]);
	number(&w, "stageId", so_get_u16(p + 0x47));
	so_jw_key(&w, "players");
	so_jw_array_begin(&w);
	for (unsigned i = 0; i < 4; i++) {
		const u8 *result = p + 0x15 + 9 * i;
		const u8 *info = p + 0x39 + 0x24 * i;
		so_jw_object_begin(&w);
		text(&w, "fbUid", i < match->player_count ? match->players[i].uid : "");
		number(&w, "slotType", result[0]);
		number(&w, "stocksRemaining", result[1]);
		so_jw_key(&w, "damageDone");
		so_jw_decimal6(&w, damage[i] / 1000000, damage[i] % 1000000);
		number(&w, "characterId", info[0x60]);
		number(&w, "colorId", info[0x63]);
		number(&w, "startingStocks", info[0x62]);
		number(&w, "startingPercent", so_get_u16(info + 0x70));
		so_jw_object_end(&w);
	}
	so_jw_array_end(&w);
	return finish(&w);
}

int so_ranked_status_body(char *out, int capacity, const SoUser *user,
	const SoMatchResult *match, const u8 *p, u32 size)
{
	SoJsonWriter w;
	char event[24];
	const char *status;
	if (size != 2 || !context_ok(user, match))
		return -1;
	if (p[0] == 0xC2 && p[1] <= 1)
		status = p[1] ? "abnormal_completion" : "normal_completion";
	else if (p[0] == 0xC4 && p[1] >= 10 && p[1] <= 12) {
		so_snprintf(event, sizeof(event), "game_setup_%u", (unsigned)p[1] - 9);
		status = event;
	} else if (p[0] == 0xC4 && p[1] >= 20 && p[1] <= 22) {
		so_snprintf(event, sizeof(event), "game_start_%u", (unsigned)p[1] - 19);
		status = event;
	} else
		return -1;
	begin(&w, out, capacity,
		"mutation ($report: OnlineMatchStatusReportInput!) { reportOnlineMatchStatus(report: $report) }",
		user, match);
	text(&w, "status", status);
	return finish(&w);
}

int so_ranked_report_ack(const char *body, u32 size, int game,
	char *upload, int capacity)
{
	SoJson doc, data, result, field;
	int success;
	if (!upload || capacity <= 0)
		return -1;
	upload[0] = '\0';
	if (so_json_parse(&doc, body, size) < 0)
		return -1;
	if (so_json_get(&doc, "errors", &field) == 0) {
		if (so_json_type(&field) != SO_JSON_ARRAY)
			return -1;
		if (so_json_count(&field) != 0)
			return 0;
	}
	if (so_json_get(&doc, "data", &data) < 0 ||
	    so_json_get(&data, game ? "reportOnlineGame" : "reportOnlineMatchStatus", &result) < 0)
		return -1;
	if (!game)
		return so_json_bool(&result, &success) < 0 ? -1 : success;
	if (so_json_get(&result, "success", &field) < 0 || so_json_bool(&field, &success) < 0)
		return -1;
	if (!success)
		return 0;
	if (so_json_get(&result, "uploadUrl", &field) == 0 && so_json_type(&field) != SO_JSON_NULL) {
		if (so_json_string(&field, upload, capacity) < 0 ||
		    strncmp(upload, "https://", sizeof("https://") - 1)) {
			upload[0] = '\0';
			return -1;
		}
	}
	return 1;
}
