# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
"""Zeichnet das Logo der Klangschere (Schere, die eine Tonwelle schneidet) und macht daraus logo.svg, logo.png und symbol.ico. Aufruf: python logo.py"""

import base64, glob, json, os, re, struct, subprocess, tempfile

H = os.path.dirname(os.path.abspath(__file__))
O = os.path.join(H, 'quelle', 'oberflaeche')


def schere(ring, dick, r, spitzen, balken, bd, niet):
    """Zwei Griffe links, zwei Klingen nach rechts, im offenen Maul die Tonwelle"""
    (rx, ry), (tx, ty) = ring, spitzen
    px, py = 31, 32
    t = ''
    for v in (1, -1):
        gx, gy = rx, 32 + v * ry
        l = ((px - gx) ** 2 + (py - gy) ** 2) ** 0.5
        ax, ay = gx + (px - gx) / l * r, gy + (py - gy) / l * r
        t += f'<circle cx="{gx}" cy="{gy}" r="{r}"/><path d="M{ax:.1f} {ay:.1f}L{tx} {32 - v * ty}"/>'
    b = ''.join(f'<path d="M{x} {32 - h}V{32 + h}"/>' for x, h in balken)
    return (
        f'<g fill="none" stroke="#fff" stroke-width="{dick}" stroke-linecap="round">{t}</g><g stroke="#a7f3e4" stroke-width="{bd}" stroke-linecap="round">{b}</g>'
        + (f'<circle cx="{px}" cy="{py}" r="{niet}" fill="#17818f"/>' if niet else '')
    )


def svg(klein=False):
    m = (
        schere((14.5, 12.5), 6.5, 7, (53, 20), [(47, 5.5), (57, 10)], 6, 0)
        if klein
        else schere((15, 12), 4.6, 7.2, (53, 20.5), [(42.5, 4), (49.5, 10.5), (56.5, 6)], 3.8, 1.7)
    )
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><defs><linearGradient id="kv" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#14b8a6"/><stop offset="1" stop-color="#2563eb"/></linearGradient></defs><rect width="64" height="64" rx="15" fill="url(#kv)"/>{m}</svg>'


def bilder(liste):
    """SVG in PNG umrechnen, mit dem Edge, der in Windows steckt"""
    edge = next(
        p
        for b in (os.environ['ProgramFiles(x86)'], os.environ['ProgramFiles'])
        for p in glob.glob(b + r'\Microsoft\Edge\Application\msedge.exe')
    )
    s = (
        '<pre id=o></pre><script>(async()=>{const a=[];for(const [q,g] of '
        + json.dumps([['data:image/svg+xml;base64,' + base64.b64encode(q.encode()).decode(), g] for q, g in liste])
        + '){const i=new Image(g,g);i.src=q;await i.decode();const c=document.createElement("canvas");c.width=c.height=g;c.getContext("2d").drawImage(i,0,0,g,g);a.push(c.toDataURL())}o.textContent=a.join("|")})()</script>'
    )
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        f = os.path.join(t, 'l.html')
        open(f, 'w', encoding='utf8').write(s)
        r = subprocess.run(
            [
                edge,
                '--headless',
                '--disable-gpu',
                '--user-data-dir=' + os.path.join(t, 'p'),
                '--virtual-time-budget=8000',
                '--dump-dom',
                'file:///' + f.replace('\\', '/'),
            ],
            capture_output=True,
            timeout=50,
        ).stdout.decode()
    return [base64.b64decode(x.split(',')[1]) for x in re.search(r'<pre id="o">(.+?)</pre>', r).group(1).split('|')]


if __name__ == '__main__':
    G = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    g, k = svg(), svg(True)
    B = bilder([(k if x <= 32 else g, x) for x in G] + [(g, 512)])
    open(os.path.join(O, 'logo.svg'), 'w', encoding='utf8').write(g)
    open(os.path.join(O, 'logo-klein.svg'), 'w', encoding='utf8').write(k)
    open(os.path.join(H, 'logo.png'), 'wb').write(B[-1])
    p = 6 + 16 * len(G)
    kopf = struct.pack('<3H', 0, 1, len(G))
    for x, b in zip(G, B):
        kopf += struct.pack('<4B2H2I', x % 256, x % 256, 0, 0, 1, 32, len(b), p)
        p += len(b)
    open(os.path.join(O, 'symbol.ico'), 'wb').write(kopf + b''.join(B[:-1]))
    print('Logo fertig')
