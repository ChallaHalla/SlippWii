#ifndef SO_RANKED_REPORT_H
#define SO_RANKED_REPORT_H

#include "so_mm.h"

#define SO_RANKED_GAME_REPORT_SIZE 369

/* Build a GraphQL request body. Callers own and clear the credential-bearing
 * buffer. These routines perform no I/O and do not retain the account. */
int so_ranked_game_body(char *out, int capacity, const SoUser *user,
	const SoMatchResult *match, const char *iso_hash, const u8 *record, u32 size);
int so_ranked_status_body(char *out, int capacity, const SoUser *user,
	const SoMatchResult *match, const u8 *record, u32 size);

/* Parse a successful HTTP response body. Returns -1 for malformed replies,
 * 0 for rejection and 1 for acknowledgment. The game reply may include
 * an upload URL. A status reply never produces an upload destination. */
int so_ranked_report_ack(const char *body, u32 size, int game,
	char *upload, int capacity);

#endif
