/* macOS adapter for a manual, credential-free production handshake.
 * No matchmaking, user configuration, Lab harness or game code is linked. */
#include <arpa/inet.h>
#include <netdb.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
#include "so_alloc.h"
#include "so_config.h"
#include "so_platform.h"
#include "so_tcp.h"
#include "so_tls.h"
#include "so_ws.h"

#define HOST "matchmaking.slippi.gg"
#define PATH_QUEUE "/v1/queue"
static int fd = -1;
static struct sockaddr_in endpoint;

u64 so_time_us(void) { return clock_gettime_nsec_np(CLOCK_MONOTONIC) / 1000; }
u32 so_time_ms(void) { return (u32)(so_time_us() / 1000); }
u32 so_ticks(void) { return (u32)so_time_us(); }
u32 so_random(void) { return arc4random(); }
void *so_malloc(u32 n) { return malloc(n); }
void so_free(void *p) { free(p); }

void so_tcp_close(void)
{
	if (fd >= 0)
		close(fd);
	fd = -1;
}

int so_tcp_is_open(void) { return fd >= 0; }

int so_tcp_open(u32 addr, u16 port, u32 timeout_ms, volatile int *cancel)
{
	int on = 1;
	(void)cancel;
	if (fd >= 0 || addr != ntohl(endpoint.sin_addr.s_addr) || port != 443)
		return -1;
	fd = socket(AF_INET, SOCK_STREAM, 0);
	struct timeval limit = {timeout_ms / 1000, (timeout_ms % 1000) * 1000};
	if (fd < 0 || setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &on, sizeof(on)) ||
	    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &limit, sizeof(limit)) ||
	    connect(fd, (struct sockaddr *)&endpoint, sizeof(endpoint))) {
		so_tcp_close();
		return -1;
	}
	return 0;
}

int so_tcp_send(const u8 *data, u32 len, u32 timeout_ms)
{
	u32 sent = 0, start = so_time_ms();
	while (sent < len) {
		u32 elapsed = so_time_ms() - start;
		struct pollfd p = {fd, POLLOUT, 0};
		if (elapsed >= timeout_ms || poll(&p, 1, timeout_ms - elapsed) <= 0)
			return SO_TCP_TIMEOUT;
		ssize_t count = send(fd, data + sent, len - sent, 0);
		if (count <= 0)
			return SO_TCP_CLOSED;
		sent += (u32)count;
	}
	return (int)sent;
}

int so_tcp_recv(u8 *data, u32 len, u32 timeout_ms)
{
	struct pollfd p = {fd, POLLIN, 0};
	int ready = poll(&p, 1, timeout_ms);
	if (ready <= 0)
		return ready;
	ssize_t count = recv(fd, data, len, 0);
	return count > 0 ? (int)count : SO_TCP_CLOSED;
}

int main(int argc, char **argv)
{
	if (argc != 2 || strcmp(argv[1], "--production-handshake") ||
	    strcmp(SO_MM_URL_DEFAULT, "wss://" HOST PATH_QUEUE)) {
		fprintf(stderr, "Expected --production-handshake and the release queue URL. No connection made.\n");
		return 2;
	}
	alarm(20);
	struct addrinfo hints = {.ai_family = AF_INET, .ai_socktype = SOCK_STREAM}, *result;
	if (getaddrinfo(HOST, "443", &hints, &result)) {
		fprintf(stderr, "Could not resolve matchmaking host.\n");
		return 1;
	}
	memcpy(&endpoint, result->ai_addr, sizeof(endpoint));
	freeaddrinfo(result);
	u8 seed[32];
	arc4random_buf(seed, sizeof(seed));
	so_tls_add_entropy(seed, sizeof(seed));
	memset(seed, 0, sizeof(seed));
	int rc = so_tls_open(HOST, ntohl(endpoint.sin_addr.s_addr), 443, 1, 8000, NULL);
	if (rc) {
		fprintf(stderr, "Transport failed (%d), BearSSL error %d\n", rc, so_tls_error());
		so_tls_close();
		return 1;
	}
	SoTlsStats stats;
	so_tls_stats(&stats);
	printf("TLS 0x%04x, suite 0x%04x, connect %u ms, handshake %u ms\n",
		stats.version, stats.suite, stats.connect_ms, stats.handshake_ms);
	rc = so_ws_open(HOST, 443, 1, PATH_QUEUE, 5000);
	printf("WebSocket HTTP %d, result %d. No queue message sent.\n", so_ws_status(), rc);
	if (!rc)
		so_ws_close();
	so_tls_close();
	return rc != 0;
}
