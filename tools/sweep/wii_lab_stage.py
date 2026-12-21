"""Prepare only a disposable copy inside the lab build container."""

import ipaddress
import sys
from pathlib import Path


def replace(path, before, after):
    path = Path(path)
    data = path.read_bytes()
    if data.count(before.encode()) != 1:
        raise SystemExit(f"Unexpected source in {path}: {before}")
    path.write_bytes(data.replace(before.encode(), after.encode()))


def stage(host, production=False, async_css=False):
    if Path.cwd() != Path("/work") or Path(".git").exists():
        raise SystemExit("Run through the isolated build script")
    namespace = b"slipprnk" if production else b"slipplab"
    # Keep all paths the same length as the release, including the config filename.
    for path in Path("Nintendont").rglob("*"):
        if path.suffix in (".c", ".h") and "tests" not in path.parts:
            data = path.read_bytes()
            changed = (
                data.replace(b'/slippwii"', b"/" + namespace + b'"')
                .replace(b"/slippwii_nincfg", b"/" + namespace + b"_nincfg")
                .replace(b"slippwii/", namespace + b"/")
            )
            if changed != data:
                path.write_bytes(changed)
    loader = Path("Nintendont/loader/source")
    replace(
        loader / "main.c",
        "LuckyStats_Run(PrepareSlippiRTC() + 946684800, argsboot == false && !SlippWiiMenuTest);",
        "(void)PrepareSlippiRTC();",
    )
    replace(loader / "menu.c", "SlippWii_Update();", "/* Lab builds never update. */")
    replace(
        loader / "menu.c",
        '"Check for Updates"',
        '"Ranked production"' if production else '"LAN lab only"',
    )
    replace(
        loader / "menu.c",
        "[SlippWii %s]",
        "[SlippWii Ranked %s]" if production else "[SlippWii Lab %s]",
    )
    if not production:
        replace(loader / "menu.c", "Accounts_Menu();", "/* Fixed lab account. */")
    replace(
        "Nintendont/kernel/Makefile",
        "SO_CFLAGS := -std=gnu99",
        "SO_CFLAGS := -DSO_WII_LOBBY -std=gnu99",
    )
    so = Path("Nintendont/kernel/slippi_online")
    replace(
        loader / "main.c",
        "const WCHAR *devNameFF = MountDevice(i);",
        'if (!argsboot) ShowMessageScreen(i == DEV_SD ? "Lab: mounting SD" : "Lab: checking USB");\n\t\tconst WCHAR *devNameFF = MountDevice(i);',
    )
    replace(
        loader / "main.c",
        "FPAD_Init();",
        'if (!argsboot) ShowMessageScreen("Lab: starting controllers");\n\t\tFPAD_Init();',
    )
    replace(
        loader / "main.c",
        "LoadTitles();",
        'if (!argsboot) ShowMessageScreen("Lab: reading titles");\n\t\tLoadTitles();',
    )
    replace(
        loader / "main.c",
        "Accounts_Load();",
        'if (!argsboot) ShowMessageScreen("Lab: reading account");\n\t\tAccounts_Load();',
    )
    replace(
        loader / "main.c",
        "Storage_Update();",
        'if (!argsboot) ShowMessageScreen("Lab: checking free space");\n\t\tStorage_Update();',
    )
    replace(
        loader / "main.c",
        "if (LoadNinCFG() == false)",
        'if (!argsboot) ShowMessageScreen("Lab: reading settings");\n\t\tif (LoadNinCFG() == false)',
    )
    replace(
        loader / "main.c",
        "if (LoadSlippiDat() == false)",
        'if (!argsboot) ShowMessageScreen("Lab: reading Slippi data");\n\t\tif (LoadSlippiDat() == false)',
    )
    replace(
        loader / "main.c",
        "bool got_nick = PrepareSlippiNickname();",
        'if (!argsboot) ShowMessageScreen("Lab: reading nickname");\n\t\tbool got_nick = PrepareSlippiNickname();',
    )
    replace(
        loader / "main.c",
        "ReconfigVideo(rmode);",
        'if (!argsboot) ShowMessageScreen("Lab: configuring video");\n\t\tReconfigVideo(rmode);',
    )
    if production:
        iso = Path("/out/iso-md5.txt").read_text().strip()
        if len(iso) != 32 or any(c not in "0123456789abcdef" for c in iso):
            raise SystemExit("Expected a verified Melee image identity")
        replace(
            "Nintendont/kernel/Makefile",
            "CFLAGS	:= -mbig-endian -O3",
            "CFLAGS	:= -DSO_WII_RANKED_LIVE -DSO_WII_REPORT_TLS"
            + (" -DSO_WII_ASYNC_CSS" if async_css else "")
            + " -mbig-endian -Os",
        )
        replace(
            so / "so_config.h",
            "#define SO_CONFIG_H",
            f'#define SO_CONFIG_H\n#define RANKED_ISO_HASH "{iso}"',
        )
        replace(
            so / "so_config.c",
            "n = so_read_file(SO_CONFIG_PATH, text, FILE_MAX - 1);",
            "n = -1;",
        )
        replace(
            loader / "main.c",
            "ncfg->Config |= NIN_CFG_NETWORK;",
            "ncfg->Config |= NIN_CFG_NETWORK | NIN_CFG_SLIPPI_REPLAYS;",
        )
        return
    tls_root = Path("/out/root.hex")
    if async_css and not tls_root.is_file():
        raise SystemExit("The async CSS experiment needs the Lab HTTPS fixture root")
    if tls_root.is_file():
        point = bytes.fromhex(tls_root.read_text().strip())
        if len(point) != 65 or point[0] != 4:
            raise SystemExit("Invalid private fixture public root")
        replace(
            "Nintendont/kernel/Makefile",
            "-DSO_WII_LOBBY -std=gnu99",
            "-DSO_WII_LOBBY -DSO_WII_REPORT_TLS -std=gnu99",
        )
        # Fit the HTTPS client and its trust data in the reserved kernel regions.
        replace("Nintendont/kernel/Makefile", "CFLAGS\t:= -mbig-endian -O3",
                "CFLAGS\t:= -mbig-endian -Os" + (" -DSO_WII_ASYNC_CSS" if async_css else ""))
        replace(
            so / "so_config.h",
            "#define SO_CONFIG_H",
            "#define SO_CONFIG_H\n#define LAB_REPORT_ROOT "
            + ",".join(hex(b) for b in point),
        )
    # No credential or destination is ever taken from a card in this build.
    replace(
        so / "so_config.h",
        "#define SO_CONFIG_H",
        '#define SO_CONFIG_H\n#define LAB_URL "ws://'
        + host
        + ':43180/v1/queue"\n#define LAB_REPORT_HOST "'
        + host
        + '"',
    )
    replace(
        so / "so_config.c",
        "n = so_read_file(SO_CONFIG_PATH, text, FILE_MAX - 1);",
        "n = -1;",
    )
    replace(
        so / "so_config.c",
        "n = so_read_file(config->user_path, text, FILE_MAX - 1);",
        "n = -1;",
    )
    replace(so / "so_config.c", "local-test-uid-wii", "local-test-uid-p2")
    replace(so / "so_config.c", "dummy-play-key-wii", "dummy-2")
    replace(so / "so_config.c", "WIIT#001", "LAB#002")
    replace(so / "so_config.c", "Test Wii", "SlippWii Lab")
    replace(so / "so_config.c", "3.6.4" + chr(92), "3.7.0" + chr(92))
    (so / "so_test_config.inc").write_text(
        '"mm_url=" LAB_URL "\\nlocal_port=41102\\nstun_hosts=\\nlog_host='
        + host
        + ':51450\\ntest_control=0\\n"\n'
    )


if __name__ == "__main__":
    host = ipaddress.IPv4Address(sys.argv[1])
    if not any(
        host in ipaddress.IPv4Network(cidr)
        for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    ):
        raise SystemExit("Expected a private LAN IPv4 address")
    stage(
        str(host),
        "--production" in sys.argv[2:] or "--production-async-css" in sys.argv[2:],
        "--async-css" in sys.argv[2:] or "--production-async-css" in sys.argv[2:],
    )
