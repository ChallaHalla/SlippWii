/* Only staged into the manual transport build, replacing the queue worker.
 * Use the existing worker stack and the CSS message box for the result. */
static void run_session(void)
{
	const char *host = "matchmaking.slippi.gg";
	const char *message = "Connection check failed";
	SoTlsStats stats;
	int http = 0, rc;
	S.stage = W_CONNECTING;
	if (S.cancel) {
		S.stage = W_IDLE;
		return;
	}
	so_tls_set_test_root(NULL);
	rc = so_tls_open(host, S.addr, 443, 1, CONNECT_TIMEOUT_MS + HANDSHAKE_TIMEOUT_MS, &S.cancel);
	so_tls_stats(&stats);
	if (!rc && !S.cancel) {
		rc = so_ws_open(host, 443, 1, "/v1/queue", HANDSHAKE_TIMEOUT_MS);
		http = so_ws_status();
		if (!rc) {
			so_ws_close();
			message = "PASS TLS and HTTP 101";
		} else {
			message = "WebSocket check failed";
		}
	}
	int tls_error = so_tls_error();
	so_tls_close();
	so_log("transport: result %d http %d tls %d version %u suite %u tcp_ms %u tls_ms %u cancelled %d",
		rc, http, tls_error, (unsigned)stats.version, (unsigned)stats.suite,
		(unsigned)stats.connect_ms, (unsigned)stats.handshake_ms, (int)S.cancel);
	if (S.cancel)
		S.stage = W_IDLE;
	else
		fail(message); /* End the search in the CSS even on success. */
}
