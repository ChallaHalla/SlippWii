#ifndef SO_RANKED_UPLOAD_H
#define SO_RANKED_UPLOAD_H

#include "global.h"

#ifdef SO_WII_RANKED_LIVE
/* The secondary-drive writer calls this only after a successful close. */
void so_ranked_replay_closed(const char *path);
int so_ranked_upload(const char *url, const char *match, u32 game, u32 tiebreak);
#endif
#endif
