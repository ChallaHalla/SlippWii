"""Run the offline set tests and capture a local HTML report with Chrome."""
from html import escape
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
out = root / 'build/set-screenshots'
out.mkdir(parents=True, exist_ok=True)
chrome = (os.getenv('CHROME') or shutil.which('chromium') or shutil.which('google-chrome')
          or '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
run = subprocess.run(['sh', 'Nintendont/kernel/slippi_online/tests/run_local_set.sh'],
                     cwd=root, env=dict(os.environ, SO_SET_TRACE='1'),
                     check=True, stdout=subprocess.PIPE, text=True)
(out / 'trace.txt').write_text(run.stdout)
sets, games, log = [], [], []
for line in run.stdout.splitlines():
    if line.startswith('game '):
        games.append(tuple(map(int, line.split()[1:])))
    else:
        log.append(line)
        if line.startswith('ok: simulated set'):
            sets.append(games)
            games = []
if not sets or games:
    raise ValueError('Incomplete set trace')

style = """
<meta charset=utf-8><style>
*{box-sizing:border-box}body{margin:0;background:#101520;color:#f7f9ff;font:22px Helvetica,Arial;padding:48px 64px}
header,footer,.row{display:flex;align-items:center;justify-content:space-between}
header{padding-bottom:23px;border-bottom:1px solid #394150;font-weight:bold}
small,footer{font:17px Menlo,monospace;color:#abb8d0}
b,.p1{color:#66ebc1}.p2{color:#ffae79}h1{font-size:46px;letter-spacing:-1px;margin:32px 0 12px}
p{color:#bfcbdf;margin:0 0 32px}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}
article,pre{background:#1c2535;border:1px solid #364258;border-radius:16px;padding:24px}
strong{font-size:38px}span{display:inline-block;margin:19px 8px 0 0;background:#101520;padding:9px 15px;border-radius:8px;font-weight:bold}
pre{font:18px/1.54 Menlo,monospace;margin-top:24px}footer{margin-top:28px}
.score{font-size:72px;letter-spacing:2px;font-weight:bold;text-align:center;margin:48px 0}
section{border-top:1px solid #364258;padding:20px 0 0;margin-top:20px;font-size:24px}
h2{margin:24px 0 0;font-size:32px}a{color:inherit;text-decoration:none}
</style><header>SlippWii &nbsp; / &nbsp; LAB <small>LOCAL SIMULATION &nbsp; · &nbsp; SCRIPTED GAMES</small></header>
"""
def capture(name, body, height):
    html = out / (name + '.html')
    html.write_text(style + body)
    with tempfile.TemporaryDirectory() as profile:
        subprocess.run([chrome, '--headless', '--disable-background-networking',
                        '--no-first-run', '--disable-extensions', '--user-data-dir=' + profile,
                        '--window-size=1280,' + str(height), '--force-device-scale-factor=1',
                        '--screenshot=' + str(html.with_suffix('.png')), html.as_uri()], check=True)

def score(g):
    return f'<b>{g[4]}</b> – <i class=p2>{g[5]}</i>'

cards = ''
for i, rows in enumerate(sets, 1):
    chips = ''.join(f'<span class=p{g[3]}>P{g[3]}</span>' for g in rows)
    cards += f'<a href="set-{i}.html"><article><div class=row><small>SET 0{i}</small><strong>{score(rows[-1])}</strong></div>{chips}</article></a>'
    detail = ''
    for game, pick, stage, winner, a, b in rows:
        detail += f"""<article><small>GAME 0{game}</small>
        <h2 class=p{winner}>P{winner} wins</h2><section class=row>Stage ID <strong>{stage}</strong></section>
        <section class=row>Picked by <b class=p{pick}>P{pick}</b></section>
        <section class=row>Set score <strong>{a} – {b}</strong></section></article>"""
    capture(f'set-{i}', f"""<h1>Set 0{i} &nbsp; / &nbsp; Best of three</h1>
    <div class=score><b>P1</b> &nbsp; {score(rows[-1])} &nbsp; <b class=p2>P2</b></div>
    <div class=grid>{detail}</div><footer><a href="index.html">← All sets</a>Stage IDs from preparation packets · Winners supplied by test</footer>""", 826)
capture('index', f"""<h1>All {len(sets)} sets passed</h1>
<p>{sum(map(len, sets))} scripted games &nbsp; · &nbsp; Each box shows one game’s winner, in order.</p>
<div class=grid>{cards}</div><pre>{escape(chr(10).join(log))}</pre>
<footer>In-memory packet tests &nbsp; / &nbsp; Mock scoring <a href="trace.txt">View trace →</a></footer>""", 1020)
print(out / 'index.html')
