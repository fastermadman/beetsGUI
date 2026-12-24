# PyInstaller recipe. SPIKE_SHAPE is onedir, onefile or pywebview.
import os
from PyInstaller.utils.hooks import collect_all, collect_submodules, copy_metadata

shape = os.environ['SPIKE_SHAPE']
root = os.path.abspath(os.path.join(SPECPATH, '..', '..'))
tools = os.path.abspath(os.environ['SPIKE_TOOLS'])
naive = os.environ.get('SPIKE_NAIVE') == '1'     # control: no plugin help

datas = [(os.path.join(root, 'beetsgui.html'), '.'), (os.path.join(root, 'assets'), 'assets'),
         (os.path.join(SPECPATH, 'locales'), 'locales')]
binaries = [(os.path.join(tools, t), 'tools') for t in ('ffmpeg', 'fpcalc')]
hidden = []

if not naive:
    # beets finds plugins by name at run time, so nothing in the code tells
    # the bundler they exist. beetsplug is a namespace package shared with
    # third-party plugins; collect_submodules sees all installed ones.
    hidden += collect_submodules('beetsplug', on_error='ignore')
    for package in ('beets', 'langdetect', 'mediafile'):
        d, b, h = collect_all(package)
        datas += d; binaries += b; hidden += h
    d, _, _ = collect_all('beetsplug')      # lastgenre's genre lists
    datas += d
    datas += copy_metadata('beets')
    # A user's own plugin may import any of the standard library, not just
    # the parts this app happens to use.
    if os.environ.get('SPIKE_FULL_STDLIB', '1') == '1':
        import sys
        skip = {'antigravity', 'this', 'idlelib', 'lib2to3', 'tkinter', 'turtle',
                'turtledemo', 'test', 'ensurepip', 'nt', 'winreg', 'msvcrt', 'winsound', '_winapi'}
        hidden += [m for m in sys.stdlib_module_names if m not in skip and not m.startswith('_')]

window = shape == 'pywebview'
entry = os.path.join(SPECPATH, 'window_pywebview.py' if window else 'sidecar.py')
a = Analysis([entry], pathex=[root, SPECPATH, os.environ.get('SPIKE_WINDOW_SRC', SPECPATH)],
             binaries=binaries, datas=datas, hiddenimports=hidden,
             excludes=['tkinter', 'PyInstaller', 'imageio_ffmpeg'])
pyz = PYZ(a.pure)
opts = dict(console=not window, strip=False, upx=False)
if shape == 'onefile':
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name='segue-engine', **opts)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='Segue' if window else 'segue-engine', **opts)
    coll = COLLECT(exe, a.binaries, a.datas, name='Segue' if window else 'segue-engine')
    if window:
        app = BUNDLE(coll, name='Segue.app', icon=os.path.join(root, 'assets', 'beetsGUI.icns')
                     if os.path.exists(os.path.join(root, 'assets', 'beetsGUI.icns')) else None,
                     bundle_identifier='com.segue.spike.pywebview',
                     info_plist={'NSAppTransportSecurity': {'NSAllowsLocalNetworking': True},
                                 'NSHighResolutionCapable': True})
