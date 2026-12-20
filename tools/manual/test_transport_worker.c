/* Exercise the exact staged worker with no network or user configuration. */
#include <assert.h>
#include <string.h>
#include "so_tls.h"
#include "so_ws.h"

#define CONNECT_TIMEOUT_MS 5000
#define HANDSHAKE_TIMEOUT_MS 10000
enum { W_IDLE, W_CONNECTING };
static struct { int cancel, stage; u32 addr; } S;
static int tls_rc, ws_rc, opened, upgraded, ws_closed, closed;
static const char *result;
static void fail(const char *text) { result = text; }
static void so_log(const char *fmt, ...) { (void)fmt; }
void so_tls_set_test_root(const u8 *root) { assert(!root); }
void so_tls_stats(SoTlsStats *out) { memset(out, 0, sizeof(*out)); }
int so_tls_open(const char *host, u32 addr, u16 port, int secure, u32 ms, volatile int *cancel)
{
	assert(!strcmp(host,"matchmaking.slippi.gg") && port==443 && secure && ms==15000);
	assert(addr==S.addr && cancel==&S.cancel);
	opened++;
	return tls_rc;
}
int so_ws_open(const char *host, u16 port, int def, const char *path, u32 ms)
{
	assert(!strcmp(host,"matchmaking.slippi.gg") && port==443 && def && ms==10000);
	assert(!strcmp(path,"/v1/queue"));
	upgraded++;
	return ws_rc;
}
int so_ws_status(void) { return ws_rc ? 403 : 101; }
void so_ws_close(void) { ws_closed++; }
void so_tls_close(void) { closed++; }
int so_tls_error(void) { return tls_rc ? 62 : 0; }

#include "wii_transport.inc"

int main(void)
{
	S.cancel=1;
	run_session();
	assert(!opened && !upgraded && !result);
	S.cancel=0;
	tls_rc=-2100;
	run_session();
	assert(opened==1 && !upgraded && closed==1 && !strcmp(result,"Connection check failed"));
	tls_rc=0;
	ws_rc=-2200;
	run_session();
	assert(opened==2 && upgraded==1 && closed==2 && !ws_closed && !strcmp(result,"WebSocket check failed"));
	ws_rc=0;
	run_session();
	assert(opened==3 && upgraded==2 && closed==3 && ws_closed==1 && !strcmp(result,"PASS TLS and HTTP 101"));
}
