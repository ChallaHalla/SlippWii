#include "so_ranked_upload.h"
#ifdef SO_WII_RANKED_LIVE
#include "so_alloc.h"
#include "so_platform.h"
#include "so_ranked_http.h"
#include "so_replay_gzip.h"
#include "so_socket.h"
#include "so_util.h"
#include "../common.h"
#include "string.h"

/* Protected by the same filesystem lock as secondary-drive opens. */
static char (*closed_paths)[56];
static u8 next_path;

void so_ranked_replay_closed(const char *path)
{
	so_fs_lock();
	if (!closed_paths) {
		closed_paths = so_malloc(8 * sizeof(*closed_paths));
		if (closed_paths)
			memset(closed_paths, 0, 8 * sizeof(*closed_paths));
	}
	if (closed_paths) {
		strlcpy(closed_paths[next_path], path, sizeof(*closed_paths));
		next_path = (next_path + 1) % 8;
	}
	so_fs_unlock();
}

typedef struct {
	FIL file;
	u8 bounce[2048] __attribute__((aligned(32)));
	u8 reply[4096] __attribute__((aligned(32)));
} Replay;

static int read_replay(void *source, u32 offset, u8 *out, u32 size)
{
	Replay *r = source;
	return so_file_read_at(&r->file, offset, out, size, r->bounce, sizeof(r->bounce));
}

static int matches_replay(Replay *r, const char *match, u32 game, u32 tie)
{
	u8 *p = r->reply;
	if (read_replay(r, 0, p, 17) != 17 ||
	    memcmp(p, "\x7b\x55\x03raw[$U#l", 11) ||
	    so_get_u32(p + 11) < 0x2f9 || p[15] != 0x35 || !p[16])
		return 0;
	u32 start = 16 + p[16];
	if (read_replay(r, start, p, 0x2f9) != 0x2f9 || p[0] != 0x36)
		return 0;
	u32 len = strlen(match);
	return len < 51 && !memcmp(p + 0x2be, match, len) && p[0x2be + len] == 0 &&
		so_get_u32(p + 0x2f1) == game && so_get_u32(p + 0x2f5) == tie;
}

static int select_replay(Replay *r, const char *match, u32 game, u32 tie)
{
	for (unsigned i = 0; i < 8; i++) {
		so_fs_lock();
		unsigned slot = (next_path + 7 - i) % 8;
		FRESULT opened = closed_paths && closed_paths[slot][0] ?
			f_open_secondary_drive(&r->file, closed_paths[slot], FA_READ | FA_OPEN_EXISTING) :
			FR_NO_FILE;
		so_fs_unlock();
		if (opened != FR_OK)
			continue;
		if (matches_replay(r, match, game, tie))
			return 0;
		so_fs_lock();
		f_close(&r->file);
		so_fs_unlock();
	}
	return -1;
}

int so_ranked_upload(const char *url, const char *match, u32 game, u32 tie)
{
	const char prefix[] = "https://storage.googleapis.com/";
	u32 addr;
	if (strncmp(url, prefix, sizeof(prefix) - 1) || so_resolve("storage.googleapis.com", &addr) < 0)
		return -1;
	const char *path = url + sizeof(prefix) - 2;
	Replay *r = so_malloc(sizeof(*r));
	if (!r)
		return -1;
	int rc = -1;
	if (select_replay(r, match, game, tie) == 0) {
		SoReplayGzip gzip;
		u32 size = so_replay_gzip_init(&gzip, read_replay, r, f_size(&r->file));
		u32 response = sizeof(r->reply);
		if (size) {
			int http = so_ranked_https("storage.googleapis.com", addr, 443, NULL, path, NULL, so_replay_gzip_read,
				&gzip, size, r->reply, &response, NULL);
			rc = http >= 200 && http < 300 ? 0 : -1;
		}
		so_fs_lock();
		f_close(&r->file);
		so_fs_unlock();
	}
	so_free(r);
	return rc;
}
#endif
