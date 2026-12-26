# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later

# Bauplan der Exe für PyInstaller, wird von bauen.ps1 benutzt
import os, webview

# Aus dem Paket pywebview stammen nur die drei WebView2-Dateien von Microsoft
WEBVIEW = os.path.join(os.path.dirname(webview.__file__), 'lib')

a = Analysis(
    ['quelle/start.py'],
    pathex=['quelle'],
    datas=[
        ('quelle/oberflaeche', 'oberflaeche'),
        ('quelle/skripte', 'skripte'),
        ('LIZENZEN.txt', '.'),
        (os.path.join(WEBVIEW, 'Microsoft.Web.WebView2.Core.dll'), 'webview2'),
        (os.path.join(WEBVIEW, 'Microsoft.Web.WebView2.WinForms.dll'), 'webview2'),
        (os.path.join(WEBVIEW, 'runtimes', 'win-x64', 'native', 'WebView2Loader.dll'), 'webview2'),
    ],
    hiddenimports=['clr'],
    excludes=['webview', 'tkinter', 'matplotlib', 'PIL', 'setuptools', 'IPython', 'pytest', 'bottle'],
    noarchive=False,
)
a.datas = [d for d in a.datas if 'tests' not in d[0].replace('\\', '/').split('/')]
exe = EXE(
    PYZ(a.pure),
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Klangschere',
    console=False,
    upx=False,
    icon='quelle/oberflaeche/symbol.ico',
    version='version.txt',
)
