#ifndef SO_RANKED_HTTP_H
#define SO_RANKED_HTTP_H

#include "global.h"

typedef int (*SoRankedHttpRead)(void *source, u32 offset, u8 *out, u32 size);

/* Caller must own the TLS/TCP stream for the entire call. A non-NULL upload
 * source supplies a prepared gzip stream. The body and source are exclusive.
 * A NULL body and upload callback with size zero performs a GET.
 * The request body and reply buffer must not overlap.
 * Returns the HTTP status and replaces reply_size with the body length.
 * Returns a negative connection error, or -1 for other transport, framing,
 * or buffer errors. No redirects. */
int so_ranked_https(const char *host, u32 addr, u16 port, const u8 *test_root, const char *path,
	const u8 *body, SoRankedHttpRead upload, void *source, u32 size,
	u8 *reply, u32 *reply_size, volatile int *cancel);

#endif
