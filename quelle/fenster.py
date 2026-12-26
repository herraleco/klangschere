# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
"""Das App-Fenster: Windows-Fenster mit der eingebauten Anzeige von Windows (WebView2). Anfragen der Oberfläche landen direkt in weiche.rufe(), es gibt keinen Server und keinen Port."""

import ctypes, os, sys, traceback
from concurrent.futures import ThreadPoolExecutor
import umgebung as um, weiche

SEITE = 'https://werkzeug.invalid/'
BAU = 'https://bau.invalid/'  # .invalid ist für solche Zwecke reserviert und führt nie ins Internet
HOLEN = 'https://go.microsoft.com/fwlink/p/?LinkId=2124703'
POOL = ThreadPoolExecutor(8)
TEILE = {}
UEBERGABE = os.path.join(um.LOKAL, 'oeffnen.txt')


def _netz():
    """.NET und die mitgelieferten WebView2-Dateien laden"""
    import clr

    d = (
        os.path.join(um.HIER, 'webview2')
        if um.FEST
        else os.path.join(os.path.dirname(__import__('webview').__file__), 'lib')
    )
    n = os.path.join(d, 'runtimes', 'win-x64', 'native') if not um.FEST else d
    os.environ['PATH'] = n + os.pathsep + os.environ['PATH']
    ctypes.WinDLL(os.path.join(n, 'WebView2Loader.dll'))
    for x in (
        'System.Windows.Forms',
        'System.Drawing',
        os.path.join(d, 'Microsoft.Web.WebView2.Core.dll'),
        os.path.join(d, 'Microsoft.Web.WebView2.WinForms.dll'),
    ):
        clr.AddReference(x)


def _bytes(strom):
    """Inhalt eines .NET-Datenstroms als bytes"""
    from System.IO import MemoryStream

    if strom is None:
        return b''
    m = MemoryStream()
    strom.CopyTo(m)
    return bytes(m.ToArray())


def _strom(b):
    """bytes als .NET-Datenstrom"""
    from System import Array, Byte, IntPtr
    from System.IO import MemoryStream
    from System.Runtime.InteropServices import Marshal

    a = Array.CreateInstance(Byte, len(b))
    if b:
        Marshal.Copy(IntPtr(ctypes.cast(ctypes.c_char_p(b), ctypes.c_void_p).value), a, 0, len(b))
    return MemoryStream(a)


def _abfangen(anzeige, basis, rufe):
    """Alle Anfragen an basis selbst beantworten; alles andere bleibt gesperrt"""
    from System import Action
    from Microsoft.Web.WebView2.Core import CoreWebView2WebResourceContext

    k = anzeige.CoreWebView2
    k.AddWebResourceRequestedFilter('*', getattr(CoreWebView2WebResourceContext, 'All'))

    def anfrage(_, e):
        u = e.Request.Uri
        if u.startswith(('blob:', 'data:')):
            return
        if not u.startswith(basis):
            e.Response = k.Environment.CreateWebResourceResponse(None, 403, 'Gesperrt', '')
            return
        art = e.Request.Method
        h = e.Request.Headers
        b = h.GetHeader('Range') if h.Contains('Range') else None
        inhalt = _bytes(e.Request.Content) if art != 'GET' else b''
        warte = e.GetDeferral()

        def rechne():
            try:
                s, kopf, daten = rufe(art, u, inhalt, b)
            except Exception:
                traceback.print_exc()
                s, kopf, daten = 500, {}, b''

            def gib():
                try:
                    e.Response = k.Environment.CreateWebResourceResponse(
                        _strom(daten),
                        s,
                        'OK',
                        '\r\n'.join(
                            f'{x}: {y}'
                            for x, y in {'Cache-Control': 'no-store', 'Content-Length': len(daten), **kopf}.items()
                        ),
                    )
                except Exception:
                    traceback.print_exc()
                finally:
                    warte.Complete()

            try:
                anzeige.BeginInvoke(Action(gib))
            except Exception:
                pass  # Fenster schon zu

        POOL.submit(rechne)

    k.WebResourceRequested += anfrage


def _anzeige(eltern, fertig):
    """Anzeigefläche für die Oberfläche anlegen, fertig(v) wird danach aufgerufen"""
    from Microsoft.Web.WebView2.WinForms import WebView2, CoreWebView2CreationProperties

    v = WebView2()
    p = CoreWebView2CreationProperties()
    p.UserDataFolder = os.path.join(um.LOKAL, 'anzeige')
    p.AdditionalBrowserArguments = (
        '--autoplay-policy=no-user-gesture-required --disable-background-networking --disable-background-timer-throttling --disable-renderer-backgrounding --disable-backgrounding-occluded-windows --disable-features=msSmartScreenProtection,IntensiveWakeUpThrottling,CalculateNativeWinOcclusion'
        + (os.environ.get('STIMMEN_WERKZEUG_TEST') or '')
    )
    v.CreationProperties = p

    def da(_, e):
        if not e.IsSuccess:
            print(e.InitializationException.ToString())
            hinweis('Die Anzeige ließ sich nicht starten: ' + str(e.InitializationException.Message))
            return
        s = v.CoreWebView2.Settings
        s.AreDevToolsEnabled = bool(os.environ.get('STIMMEN_WERKZEUG_TEST'))
        s.IsStatusBarEnabled = False
        s.IsZoomControlEnabled = False
        s.AreBrowserAcceleratorKeysEnabled = False
        s.IsPasswordAutosaveEnabled = False
        s.IsGeneralAutofillEnabled = False
        fertig(v)

    v.CoreWebView2InitializationCompleted += da
    eltern.Controls.Add(v)
    return v


def hinweis(t, frage=False):
    """Kleines Windows-Fenster mit einem Hinweis oder einer Ja-Nein-Frage"""
    from System.Windows.Forms import MessageBox, MessageBoxButtons, MessageBoxIcon, DialogResult

    return (
        MessageBox.Show(
            t,
            um.NAME,
            MessageBoxButtons.YesNo if frage else MessageBoxButtons.OK,
            MessageBoxIcon.Question if frage else MessageBoxIcon.Information,
        )
        == DialogResult.Yes
    )


def im_fenster(f):
    """f im Fenster-Faden ausführen und auf das Ergebnis warten"""
    from System import Action

    if 'form' not in TEILE:
        return None
    aus = [None, None]

    def g():
        try:
            aus[0] = f()
        except Exception as e:
            aus[1] = e

    TEILE['form'].Invoke(Action(g))
    if aus[1]:
        raise aus[1]
    return aus[0]


def waehle_datei(titel, filter_):
    """Windows-Fenster zum Öffnen einer Datei"""
    if os.environ.get('STIMMEN_WERKZEUG_DATEI'):
        a, _, b = os.environ['STIMMEN_WERKZEUG_DATEI'].partition('|')
        os.environ['STIMMEN_WERKZEUG_DATEI'] = b or a
        return a  # nur für Tests: eine Datei nach der anderen

    def f():
        from System.Windows.Forms import OpenFileDialog, DialogResult

        d = OpenFileDialog()
        d.Title = titel
        d.Filter = filter_
        return d.FileName if d.ShowDialog(TEILE['form']) == DialogResult.OK else ''

    return im_fenster(f)


def waehle_dateien(titel, filter_):
    """Windows-Fenster zum Öffnen mehrerer Dateien"""
    if os.environ.get('STIMMEN_WERKZEUG_DATEI'):
        return [waehle_datei(titel, filter_)]

    def f():
        from System.Windows.Forms import OpenFileDialog, DialogResult

        d = OpenFileDialog()
        d.Title = titel
        d.Filter = filter_
        d.Multiselect = True
        return [str(x) for x in d.FileNames] if d.ShowDialog(TEILE['form']) == DialogResult.OK else []

    return im_fenster(f)


def speichern_unter(titel, filter_, name, endung, ordner):
    """Windows-Fenster „Speichern unter“"""
    if os.environ.get('STIMMEN_WERKZEUG_SPEICHERN'):
        return os.path.join(os.environ['STIMMEN_WERKZEUG_SPEICHERN'], name + endung)  # nur für Tests

    def f():
        from System.Windows.Forms import SaveFileDialog, DialogResult

        d = SaveFileDialog()
        d.Title = titel
        d.Filter = filter_
        d.FileName = name
        d.DefaultExt = endung
        d.AddExtension = True
        d.OverwritePrompt = True
        d.InitialDirectory = ordner
        return d.FileName if d.ShowDialog(TEILE['form']) == DialogResult.OK else ''

    return im_fenster(f)


def waehle_ordner(titel, start=''):
    """Windows-Fenster zum Wählen eines Ordners"""
    if os.environ.get('STIMMEN_WERKZEUG_ORDNER'):
        a, _, b = os.environ['STIMMEN_WERKZEUG_ORDNER'].partition('|')
        os.environ['STIMMEN_WERKZEUG_ORDNER'] = b or a
        return a  # nur für Tests

    def f():
        from System.Windows.Forms import FolderBrowserDialog, DialogResult

        d = FolderBrowserDialog()
        d.Description = titel
        d.ShowNewFolderButton = True
        d.SelectedPath = start or ''
        return d.SelectedPath if d.ShowDialog(TEILE['form']) == DialogResult.OK else ''

    return im_fenster(f)


def rendere(adresse, rufe, fertig, zeit):
    """Eine Seite unsichtbar öffnen (für den Videobau), bis fertig gesetzt ist. Rückgabe: rechtzeitig fertig?"""
    from System.Windows.Forms import Form

    halter = {}

    def auf():
        w = Form()
        w.ShowInTaskbar = False
        w.Opacity = 0
        w.Handle
        halter['w'] = w

        def da(v):
            _abfangen(v, BAU, rufe)
            v.CoreWebView2.Navigate(BAU + adresse)

        v = _anzeige(w, da)
        v.Handle
        v.EnsureCoreWebView2Async(None)
        halter['v'] = v

    im_fenster(auf)
    try:
        return fertig.wait(zeit)
    finally:
        im_fenster(lambda: (halter['v'].Dispose(), halter['w'].Dispose()))


def _nur_einmal():
    """Läuft die App schon, deren Fenster nach vorn holen"""
    k = ctypes.windll.kernel32
    TEILE['schloss'] = k.CreateMutexW(
        None, False, um.FRUEHER + '-App' + os.environ.get('STIMMEN_WERKZEUG_LOKAL', '').replace('\\', '/')
    )
    if k.GetLastError() != 183:
        return True
    u = ctypes.windll.user32
    h = u.FindWindowW(None, um.NAME) or u.FindWindowW(None, um.FRUEHER)
    if len(sys.argv) > 1 and os.path.isfile(sys.argv[1]):  # „Öffnen mit“: die Datei an das offene Fenster weitergeben
        with open(UEBERGABE, 'w', encoding='utf8') as f:
            f.write(os.path.abspath(sys.argv[1]))
    if h:
        if u.IsIconic(h):
            u.ShowWindow(h, 9)  # nur wiederherstellen, wenn es verkleinert ist
        u.SetForegroundWindow(h)
    return False


def oeffne(beschaeftigt, extern):
    """Fenster zeigen und warten, bis es geschlossen wird"""
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        pass
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(um.NAME)
    if not _nur_einmal():
        return

    def lauf():
        try:
            _fenster(beschaeftigt, extern)
        except Exception:
            traceback.print_exc()
            ctypes.windll.user32.MessageBoxW(
                None,
                'Die Klangschere konnte nicht starten. Einzelheiten stehen in\n'
                + os.path.join(um.LOKAL, 'protokoll.txt'),
                um.NAME,
                16,
            )

    _netz()
    from System.Threading import Thread, ThreadStart, ApartmentState

    t = Thread(ThreadStart(lauf))
    t.SetApartmentState(ApartmentState.STA)
    t.Start()
    t.Join()


def _fenster(beschaeftigt, extern):
    """Hauptfenster aufbauen und anzeigen. Läuft, bis es geschlossen wird"""
    from System import Action
    from System.Drawing import Color, Icon, Size
    from System.Windows.Forms import Application, DockStyle, Form, FormStartPosition, FormWindowState, Screen
    from Microsoft.Web.WebView2.Core import (
        CoreWebView2Environment,
        CoreWebView2PermissionKind,
        CoreWebView2PermissionState,
        CoreWebView2ScriptDialogKind,
    )

    Application.EnableVisualStyles()
    try:
        CoreWebView2Environment.GetAvailableBrowserVersionString(None)
    except Exception:
        if hinweis(
            'Auf diesem Rechner fehlt die Microsoft-Komponente „WebView2“, die das Fenster braucht. Sie ist kostenlos und auf den meisten Rechnern mit Windows 10 und 11 schon da.\n\nDie Download-Seite von Microsoft jetzt öffnen?',
            True,
        ):
            os.startfile(HOLEN)
        return
    e = um.einstellungen()
    w = Form()
    w.Text = um.NAME
    TEILE['form'] = w
    g = Screen.PrimaryScreen.WorkingArea
    m = ctypes.windll.user32.GetDpiForSystem() / 96
    w.Size = Size(min(g.Width, int(1360 * m)), min(g.Height, int(900 * m)))
    w.MinimumSize = Size(int(760 * m), int(560 * m))
    w.StartPosition = FormStartPosition.CenterScreen
    w.BackColor = Color.FromArgb(244, 246, 245)
    w.Icon = Icon(os.path.join(um.OBERFLAECHE, 'symbol.ico'))
    if e.get('gross', True) and not os.environ.get('STIMMEN_WERKZEUG_TEST'):
        w.WindowState = FormWindowState.Maximized

    def da(v):
        k = v.CoreWebView2
        _abfangen(v, SEITE, weiche.rufe)

        def recht(_, x):
            x.State = (
                CoreWebView2PermissionState.Allow
                if x.PermissionKind == CoreWebView2PermissionKind.Microphone and x.Uri.startswith(SEITE)
                else CoreWebView2PermissionState.Deny
            )

        def geht(_, x):
            if not x.Uri.startswith(SEITE):
                x.Cancel = True

        def neu(_, x):
            x.Handled = True
            extern(x.Uri)

        def menue(_, x):
            if not x.ContextMenuTarget.IsEditable:
                x.Handled = True

        def dialog(_, x):
            t, frage, wart = x.Message, x.Kind == CoreWebView2ScriptDialogKind.Confirm, x.GetDeferral()

            def zeig():
                try:
                    if x.Kind == CoreWebView2ScriptDialogKind.Beforeunload or hinweis(t, frage) or not frage:
                        x.Accept()
                finally:
                    wart.Complete()

            w.BeginInvoke(Action(zeig))

        def abgelegt(_, x):  # Datei ins Fenster gezogen: Die Seite kennt nur den Inhalt, den Pfad kennt Windows
            if x.Source.startswith(SEITE) and x.AdditionalObjects:
                L = [str(o.Path) for o in x.AdditionalObjects if hasattr(o, 'Path')]
                if L:
                    k.PostWebMessageAsString('\n'.join(L))

        k.WebMessageReceived += abgelegt
        TEILE['seite'] = k
        k.Settings.AreDefaultScriptDialogsEnabled = False
        k.PermissionRequested += recht
        k.NavigationStarting += geht
        k.NewWindowRequested += neu
        k.ContextMenuRequested += menue
        k.ScriptDialogOpening += dialog
        k.Navigate(SEITE)

    v = _anzeige(w, da)
    v.Dock = DockStyle.Fill
    v.EnsureCoreWebView2Async(None)

    def zu(_, x):
        t = beschaeftigt()
        if t and not hinweis(t + '\n\nTrotzdem schließen?', True):
            x.Cancel = True
            return
        um.merke(gross=w.WindowState == FormWindowState.Maximized)

    from System.Windows.Forms import Timer

    def vorn(*_):
        if 'seite' not in TEILE or not os.path.exists(UEBERGABE):
            return
        try:
            with open(UEBERGABE, encoding='utf8') as f:
                q = f.read()
            os.remove(UEBERGABE)
            TEILE['seite'].PostWebMessageAsString(q)
        except Exception:
            traceback.print_exc()

    uhr = Timer()
    uhr.Interval = 700
    uhr.Tick += vorn
    uhr.Start()
    w.FormClosing += zu
    Application.Run(w)
