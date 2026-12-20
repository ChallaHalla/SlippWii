"""Prepare a handshake-only Lab variant in the disposable build container."""

from pathlib import Path


def section(path, start, stop, replacement):
    data = path.read_text()
    if data.count(start) != 1 or data.count(stop) != 1:
        raise SystemExit(f"Unexpected source in {path}")
    a, b = data.index(start), data.index(stop)
    if b <= a:
        raise SystemExit(f"Unexpected section in {path}")
    path.write_text(data[:a] + replacement + data[b:])


def stage():
    if Path.cwd() != Path("/work") or Path(".git").exists():
        raise SystemExit("Use the disposable build")
    so = Path("Nintendont/kernel/slippi_online")
    loader = Path("Nintendont/loader/source")
    for path, old, new in [
        (
            loader / "main.c",
            "Accounts_Load();",
            "/* No account files in the transport build. */",
        ),
        (
            loader / "slippwii.c",
            "check_account();\t/* first: without one there's no online play to get ready */",
            'strcpy(SlippWii_AccountLine, "Transport check only");',
        ),
        (loader / "menu.c", "[SlippWii Lab %s]", "[Transport check %s]"),
        (
            so / "so_client.c",
            "(search->mode != SO_MODE_RANKED && search->mode != SO_MODE_UNRANKED)",
            "search->mode != SO_MODE_RANKED",
        ),
    ]:
        data = path.read_bytes()
        if data.count(old.encode()) != 1:
            raise SystemExit(f"Unexpected source in {path}: {old}")
        path.write_bytes(data.replace(old.encode(), new.encode()))
    section(
        so / "so_client.c",
        "static void begin_search(void)\n{",
        "/* One step of the state machine",
        """static void begin_search(void)
{
    static int tried;
    SoStun empty;
    u32 server = 0;
    int rc;
    if (tried || c.search.mode != SO_MODE_RANKED) {
        set_error("Restart for another check");
        return;
    }
    tried = 1;
    memset(&empty, 0, sizeof(empty));
    so_mutex_unlock(&c.lock);
    rc = on_wifi(0) ? -100 : so_resolve("matchmaking.slippi.gg", &server);
    so_log("transport: resolve %d", rc);
    so_mutex_lock(&c.lock);
    if (c.cancel_requested || c.search_requested)
        return;
    if (rc || !server) {
        set_error(rc == -100 ? "Wired LAN required" : "DNS check failed");
        return;
    }
    if (so_mm_start_ws(NULL, NULL, NULL, server, 0, &empty) < 0)
        set_error("Worker start failed");
    else
        set_state(SO_CLIENT_SEARCHING);
}

""",
    )
    worker = so / "so_mm_ws.c"
    section(
        worker,
        "/* Sleeps in small steps",
        "/* How much of the worker",
        Path("tools/manual/wii_transport.inc").read_text() + "\n",
    )
    section(
        worker,
        "\tchar lan[32], lan_ip[16], join[sizeof(S.join)];",
        "\tif (!sp) {",
        "\t(void)config; (void)user; (void)search;\n",
    )
    section(
        worker,
        "\tlocal = config->lan_ip",
        "\tS.state = SO_MM_CONNECTING;",
        "\tif (S.running) return -1;\n\tS.addr = server;\n",
    )
    section(so / "so_ws.c", "int so_ws_send_text(", "int so_ws_read_text(", "")
    for forbidden in ("so_ws_send_text(", "so_mm_build_join(", "so_mm_build_resume("):
        if forbidden in worker.read_text():
            raise SystemExit("Queue code still present")


if __name__ == "__main__":
    stage()
