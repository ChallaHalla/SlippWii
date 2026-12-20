#ifndef SO_REPLAY_GZIP_H
#define SO_REPLAY_GZIP_H

#include "so_ranked_http.h"

typedef struct {
	SoRankedHttpRead read;
	void *source;
	u32 raw_size, raw_offset, wire_offset, crc;
	u32 block_left;
	u8 pending[10];
	u8 pending_at, pending_size;
	u8 phase;
} SoReplayGzip;

/* Wrap a closed replay in a gzip stream using stored DEFLATE blocks.
 * Returns the size to advertise in PUT. Zero means the replay exceeds
 * the upload limit. Reinitialize before each upload attempt. */
u32 so_replay_gzip_init(SoReplayGzip *gzip, SoRankedHttpRead read, void *source, u32 size);

/* Sequential callback for so_ranked_https. */
int so_replay_gzip_read(void *stream, u32 offset, u8 *out, u32 size);

#endif
