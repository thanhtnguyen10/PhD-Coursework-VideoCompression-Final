"""Render the slide deck (deck_source + local figures) to a vector PDF with headless Firefox.

python3 -I deck_to_pdf.py <deck_source_dir> <figures_dir> <out.pdf>

The page is served on 127.0.0.1 and printed by headless Firefox through its Marionette protocol
(WebDriver:Print), so no extra software is needed. One 1920x1080 page per slide. Temporary files go to
~/deck_pdf_tmp_* (the Firefox snap cannot read /tmp or hidden folders) and are deleted at the end.
"""
import base64
import functools
import html
import http.server
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

src, figs, out_pdf = sys.argv[1:4]
work = tempfile.mkdtemp(prefix='deck_pdf_tmp_', dir=os.path.expanduser('~'))  # snap: not hidden, not /tmp
build, profile = os.path.join(work, 'build'), os.path.join(work, 'profile')
BLOBS = {  # asset ids used in the deck -> local figure files
    'fbc796e1b22afc9080f5d756a91da04c': 'fig2_paradigms.png',
    'fc26b819162a6ce72ab8527a19b119e3': 'fig3_framework.png',
    'bf72f5a2d7cec039d7f682ae2946cc5f': 'fig4_entropy.png',
    '4770ad521a49e66e80ba56e3d91ba4c6': 'slide_RD_TestSeq1.png',
    'd4ecef7dac5b95b31be12cd5ecf7de97': 'slide_RD_TestSeq2.png',
    '644cdc60f0f1d8423703105c24fa8249': 'slide_RD_TestSeq3.png',
}
BASE_CSS = """
@page { size: 1920px 1080px; margin: 0; }
* { margin: 0; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
html, body { padding: 0; }
body { font: 32px/1.2 sans-serif; counter-reset: slide; }
body > section { width: 1920px !important; height: 1080px !important; overflow: hidden !important;
  box-sizing: border-box !important; position: relative; isolation: isolate;
  break-after: page; page-break-after: always; counter-increment: slide !important; }
section[hidden], aside, noscript { display: none !important; }
h1 { font-size: 96px; font-weight: 600; } h2 { font-size: 64px; font-weight: 600; } h3 { font-size: 44px; font-weight: 600; }
p, li, h1, h2, h3, td, th { overflow-wrap: break-word; }
table { width: 100%; border-collapse: collapse; }
th, td { padding: .35em .6em; text-align: left; border-bottom: 2px solid rgba(20, 33, 61, .14); }
th { border-bottom: 2px solid rgba(20, 33, 61, .45); }
"""

# 1. assemble the page
os.makedirs(os.path.join(build, 'img'), exist_ok=True)
for f in BLOBS.values():
    shutil.copy(os.path.join(figs, f), os.path.join(build, 'img', f))
deck = json.load(open(os.path.join(src, 'deck.json')))
fonts = '&'.join(v['href'].split('?', 1)[1].replace('&display=swap', '') for v in deck['faces'].values())
sections = []
for sid in deck['order']:
    h = open(os.path.join(src, 'slides', f'{sid}.html'), encoding='utf-8').read()
    sections.append(re.sub(r'/_blob/([0-9a-f]{32})', lambda m: 'img/' + BLOBS[m.group(1)], h))
page = ('<!doctype html><html><head><meta charset="utf-8">'
        f'<title>{html.escape(deck.get("title", "Slides"))}</title>'  # becomes the PDF Title
        f'<link rel="stylesheet" href="https://fonts.googleapis.com/css2?{fonts}&display=block">'
        f'<style>{BASE_CSS}</style><style>{open(os.path.join(src, "deck.css")).read()}</style>'
        '<style>.pg::after { content: counter(slide) !important; }</style></head><body>'
        + '\n'.join(sections) + '</body></html>')
open(os.path.join(build, 'index.html'), 'w', encoding='utf-8').write(page)


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


# 2. serve it locally
http_port = free_port()
class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


handler = functools.partial(QuietHandler, directory=build)
httpd = http.server.ThreadingHTTPServer(('127.0.0.1', http_port), handler)
threading.Thread(target=httpd.serve_forever, daemon=True).start()

# 3. headless Firefox with a throw-away profile and a private Marionette port
mport = free_port()
os.makedirs(profile, exist_ok=True)
open(os.path.join(profile, 'user.js'), 'w').write(
    f'user_pref("marionette.port", {mport});\n'
    'user_pref("browser.shell.checkDefaultBrowser", false);\n'
    'user_pref("datareporting.policy.dataSubmissionEnabled", false);\n'
    'user_pref("toolkit.telemetry.reportingpolicy.firstRun", false);\n')
fx = subprocess.Popen(['/snap/bin/firefox', '--headless', '--marionette', '--no-remote', '--profile', profile],
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Marionette:
    def __init__(self, port):
        for _ in range(240):
            try:
                self.s = socket.create_connection(('127.0.0.1', port), timeout=120)
                break
            except OSError:
                time.sleep(0.5)
        else:
            raise RuntimeError('Firefox did not open its Marionette port')
        self.buf, self.n = b'', 0
        self._recv()  # greeting

    def _recv(self):
        while b':' not in self.buf:
            self.buf += self.s.recv(1 << 16)
        size, rest = self.buf.split(b':', 1)
        size = int(size)
        while len(rest) < size:
            rest += self.s.recv(1 << 20)
        self.buf = rest[size:]
        return json.loads(rest[:size])

    def cmd(self, name, params=None):
        self.n += 1
        data = json.dumps([0, self.n, name, params or {}]).encode()
        self.s.sendall(str(len(data)).encode() + b':' + data)
        while True:
            r = self._recv()
            if r[0] == 1 and r[1] == self.n:
                if r[2]:
                    raise RuntimeError(f'{name}: {r[2]}')
                return r[3]


try:
    m = Marionette(mport)
    m.cmd('WebDriver:NewSession', {'capabilities': {}})
    m.cmd('WebDriver:Navigate', {'url': f'http://127.0.0.1:{http_port}/index.html'})
    info = m.cmd('WebDriver:ExecuteAsyncScript', {'script': """
        const done = arguments[arguments.length - 1];
        const imgs = Array.from(document.images).map(i => i.complete ? 1 : new Promise(r => { i.onload = i.onerror = r; }));
        Promise.all([document.fonts.ready, ...imgs]).then(() => {
          const loaded = Array.from(document.fonts).filter(f => f.status === 'loaded').map(f => f.family);
          const bottoms = Array.from(document.querySelectorAll('body > section')).map(s => {
            let worst = 0;
            s.querySelectorAll('*').forEach(e => { if (getComputedStyle(e).position !== 'absolute') worst = Math.max(worst, e.getBoundingClientRect().bottom - s.getBoundingClientRect().top); });
            return [s.id, Math.round(worst)];
          });
          done({fonts: [...new Set(loaded)], images: document.images.length,
                broken: Array.from(document.images).filter(i => !i.naturalWidth).length, contentBottom: bottoms});
        });"""})
    info = info.get('value', info)
    print('fonts loaded:', info['fonts'], '| images:', info['images'], '| broken images:', info['broken'])
    print('lowest content edge per slide (px from top, slide is 1080):', info['contentBottom'])
    pdf = m.cmd('WebDriver:Print', {'orientation': 'portrait', 'scale': 1.0, 'background': True,
                                     'page': {'width': 50.8, 'height': 28.575},
                                     'margin': {'top': 0, 'bottom': 0, 'left': 0, 'right': 0},
                                     'shrinkToFit': False})
    data = pdf['value'] if isinstance(pdf, dict) else pdf
    open(out_pdf, 'wb').write(base64.b64decode(data))
    print('wrote', out_pdf)
    try:
        m.cmd('Marionette:Quit', {'flags': ['eForceQuit']})
    except Exception:
        pass
finally:
    try:
        fx.wait(timeout=15)  # Marionette:Quit normally ends it
    except subprocess.TimeoutExpired:
        fx.terminate()
        try:
            fx.wait(timeout=10)
        except subprocess.TimeoutExpired:
            fx.kill()
    httpd.shutdown()
    shutil.rmtree(work, ignore_errors=True)
