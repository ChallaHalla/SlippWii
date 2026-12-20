#include "so_replay_gzip.h"
#include "string.h"

#define BLOCK_SIZE 65535u
#define UPLOAD_LIMIT 10000000u

enum { GZIP_BLOCK, GZIP_DATA, GZIP_TRAILER, GZIP_END };

static void little32(u8 *out, u32 n)
{
	for (unsigned i = 0; i < 4; i++)
		out[i] = n >> (8 * i);
}

static u32 crc_bytes(u32 crc, const u8 *data, u32 size)
{
	for (u32 i = 0; i < size; i++) {
		crc ^= data[i];
		for (unsigned bit = 0; bit < 8; bit++)
			crc = (crc >> 1) ^ ((crc & 1) ? 0xedb88320u : 0);
	}
	return crc;
}

u32 so_replay_gzip_init(SoReplayGzip *g, SoRankedHttpRead read, void *source, u32 size)
{
	const u8 header[10] = {0x1f, 0x8b, 8, 0, 0, 0, 0, 0, 0, 255};
	if (!read || size > UPLOAD_LIMIT)
		return 0;
	u32 blocks = size ? (size + BLOCK_SIZE - 1) / BLOCK_SIZE : 1;
	u32 total = size + 18 + blocks * 5;
	if (total > UPLOAD_LIMIT)
		return 0;
	memset(g, 0, sizeof(*g));
	g->read = read;
	g->source = source;
	g->raw_size = size;
	g->crc = 0xffffffffu;
	memcpy(g->pending, header, sizeof(header));
	g->pending_size = sizeof(header);
	return total;
}

int so_replay_gzip_read(void *stream, u32 offset, u8 *out, u32 size)
{
	SoReplayGzip *g = stream;
	if (offset != g->wire_offset)
		return -1;
	u32 written = 0;
	while (written < size) {
		u32 count = size - written;
		if (g->pending_at < g->pending_size) {
			u32 left = g->pending_size - g->pending_at;
			if (count > left)
				count = left;
			memcpy(out + written, g->pending + g->pending_at, count);
			g->pending_at += count;
			written += count;
			continue;
		}
		if (g->phase == GZIP_END)
			break;
		if (g->phase == GZIP_TRAILER) {
			little32(g->pending, ~g->crc);
			little32(g->pending + 4, g->raw_size);
			g->pending_at = 0;
			g->pending_size = 8;
			g->phase = GZIP_END;
			continue;
		}
		if (g->phase == GZIP_BLOCK) {
			u32 left = g->raw_size - g->raw_offset;
			u32 block = left < BLOCK_SIZE ? left : BLOCK_SIZE;
			g->pending[0] = block == left;
			g->pending[1] = block;
			g->pending[2] = block >> 8;
			g->pending[3] = ~block;
			g->pending[4] = ~block >> 8;
			g->pending_at = 0;
			g->pending_size = 5;
			g->block_left = block;
			g->phase = block ? GZIP_DATA : GZIP_TRAILER;
			continue;
		}
		if (count > g->block_left)
			count = g->block_left;
		if (g->read(g->source, g->raw_offset, out + written, count) != (int)count)
			return -1;
		g->crc = crc_bytes(g->crc, out + written, count);
		g->raw_offset += count;
		g->block_left -= count;
		written += count;
		if (!g->block_left)
			g->phase = g->raw_offset == g->raw_size ? GZIP_TRAILER : GZIP_BLOCK;
	}
	g->wire_offset += written;
	return written;
}
