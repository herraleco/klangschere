# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
"""Schreibt LIZENZEN.txt: alle fremden Teile, die in der Exe stecken, mit ihren Lizenztexten. Wird von bauen.ps1 aufgerufen."""

import importlib.metadata as m, os, sys

H = os.path.dirname(os.path.abspath(__file__))
aus = [
    """Klangschere: Lizenzen der enthaltenen Teile
==================================================

Klangschere, Copyright © 2026 herraleco

Dieses Programm ist freie Software. Du darfst es unter den Bedingungen der GNU General Public License der Free Software Foundation
weitergeben und verändern, entweder nach Version 3 oder (nach deiner Wahl) jeder späteren Version. Das Programm wird in der Hoffnung
verteilt, dass es nützlich ist, aber OHNE JEDE GEWÄHR, auch ohne die Gewähr der Marktreife oder der Eignung für einen bestimmten Zweck.
Der Lizenztext und eine zusätzliche Erlaubnis für die Teile von Microsoft stehen unten.

Quelltext: https://github.com/herraleco/klangschere

Die App enthält außerdem Software anderer. Unten stehen die Namen, Fassungen und Lizenztexte.

Unter der LGPL stehen libsndfile (steckt in soundfile, https://github.com/libsndfile/libsndfile) und soxr (https://github.com/dofuuz/python-soxr,
https://sourceforge.net/projects/soxr/). Beide sind unverändert. Wer sie austauschen will, baut die App mit bauen.ps1 aus dem Quelltext neu.

Microsoft WebView2 SDK (Microsoft.Web.WebView2.Core.dll, .WinForms.dll, WebView2Loader.dll), Copyright Microsoft Corporation:
Text unten. Die Laufzeitdateien für C und C++ (vcruntime140.dll und verwandte) stammen ebenfalls von Microsoft. Die WebView2-Laufzeit selbst gehört zu Windows und ist nicht enthalten.

Die Messung der Tonhöhe (tonhoehe.py) folgt dem Verfahren pYIN in der Fassung von librosa (ISC-Lizenz, Text unten).

Sprachmodelle sind NICHT enthalten. Wer eines über „Stimme klonen“ lädt, bekommt es direkt von Hugging Face unter der dort genannten Lizenz.
""",
    '\n'
    + '=' * 90
    + '\nlibrosa (Verfahren pYIN)\n'
    + '=' * 90
    + """
Copyright (c) 2013--2023, librosa development team.

Permission to use, copy, modify, and/or distribute this software for any purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF OR
IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.
""",
]
WV = """Copyright (C) Microsoft Corporation. All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are
met:

   * Redistributions of source code must retain the above copyright
notice, this list of conditions and the following disclaimer.
   * Redistributions in binary form must reproduce the above
copyright notice, this list of conditions and the following disclaimer
in the documentation and/or other materials provided with the
distribution.
   * The name of Microsoft Corporation, or the names of its contributors
may not be used to endorse or promote products derived from this
software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
"AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
OWNER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY
THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE."""


def dazu(name, texte):
    """Einen Teil mit Überschrift und Lizenztexten anhängen"""
    aus.append('\n' + '=' * 90 + '\n' + name + '\n' + '=' * 90 + '\n' + '\n\n'.join(texte))


for name in ('LICENSE-AUSNAHME.md', 'LICENSE'):
    dazu('Klangschere: ' + name, [open(os.path.join(H, name), encoding='utf8').read()])
dazu('Python ' + sys.version.split()[0], [open(os.path.join(sys.base_prefix, 'LICENSE.txt'), encoding='utf8').read()])
dazu('Microsoft WebView2 SDK 1.0.3856.49', [WV])
for n in (
    'numpy',
    'scipy',
    'soundfile',
    'soxr',
    'pythonnet',
    'clr_loader',
    'cffi',
    'pycparser',
    'typing_extensions',
    'pyinstaller',
):
    d = m.distribution(n)
    T = []
    for f in d.files or []:
        g = str(f).replace('\\', '/').split('/')[-1].lower()
        if g.startswith(('licen', 'copying')) and not g.endswith('.py') and os.path.isfile(p := str(d.locate_file(f))):
            T.append(open(p, encoding='utf8', errors='replace').read())
    if not T:
        sys.exit('Kein Lizenztext gefunden: ' + n)
    dazu(f'{n} {d.version}', T)
open(os.path.join(H, 'LIZENZEN.txt'), 'w', encoding='utf-8-sig').write('\n'.join(aus))
print('LIZENZEN.txt:', len(aus) - 1, 'Teile')
