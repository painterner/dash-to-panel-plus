#!/usr/bin/python3
"""Check Chrome launch actions, optionally in the dedicated nested test browser."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace-state', type=Path,
                        help='Existing browser-automate-workspace launch.json; never daily Chrome')
    args = parser.parse_args()
    helper = load('chrome_window', 'chrome-new-window.py')
    installer = load('chrome_window_install', 'install-chrome-window-fix.py')
    source = Path('/usr/share/applications/google-chrome.desktop').read_text()
    patched = installer.patched_desktop(source, Path('/tmp/test helper.py'))
    assert patched.replace('Exec=/usr/bin/python3 "/tmp/test helper.py"',
                           'Exec=/usr/bin/google-chrome-stable') == source
    with tempfile.TemporaryDirectory(prefix='chrome-window-test-') as temp:
        root = Path(temp)
        for directory in ['Default', 'Profile 1', 'Profile 2']:
            (root / directory).mkdir()
        (root / 'Local State').write_text(json.dumps({'profile': {'info_cache': {
            'Default': {'name': '日常'}, 'Profile 1': {'name': '工作'},
            'Profile 2': {'is_omitted': True}, '../escape': {}, 'missing': {},
        }}}))
        assert set(dict(helper.profiles_at(root))) == {'Default', 'Profile 1'}
        assert helper.launch_argv(root, 'Profile 1')[-2:] == ['--profile-directory=Profile 1', '--new-window']
        desktop = root / 'google-chrome.desktop'
        desktop.write_text(patched)
        subprocess.run(['desktop-file-validate', str(desktop)], check=True)
    print('PASS: only New Window changed; profile selection, filtering and arguments verified')
    if not args.workspace_state:
        return
    state = json.loads(args.workspace_state.read_text())
    expected_profile = Path.home() / '.local/share/browser-automate/workspace-profile'
    assert Path(state['profile']).resolve() == expected_profile.resolve(), 'Not the dedicated test profile'
    assert state['innerDisplay'] != os.environ.get('DISPLAY'), 'Must use the nested display'
    env = dict(os.environ, DISPLAY=state['innerDisplay'], XAUTHORITY=state['authority'],
               GDK_BACKEND='x11', GTK_USE_PORTAL='0')
    for name in ['WAYLAND_DISPLAY', 'DESKTOP_STARTUP_ID', 'XDG_ACTIVATION_TOKEN']:
        env.pop(name, None)

    def desktops(environment=None):
        rows = subprocess.check_output(['wmctrl', '-d'], env=environment, text=True).splitlines()
        return {int(row.split()[0]): row.split()[1] == '*' for row in rows}

    def windows():
        rows = subprocess.check_output(['wmctrl', '-lp'], env=env, text=True).splitlines()
        return {row.split()[0]: int(row.split()[1]) for row in rows
                if int(row.split()[2]) == state['pid']}

    host_before = desktops()
    inner_before = desktops(env)
    original_workspace = next(key for key, active in inner_before.items() if active)
    before = windows()
    target_workspace = next(key for key in inner_before if key not in before.values())
    created = set()
    try:
        subprocess.run(['wmctrl', '-s', str(target_workspace)], env=env, check=True)
        subprocess.run(['/usr/bin/python3', str(ROOT / 'scripts/chrome-new-window.py'),
                        '--user-data-dir', state['profile'], '--profile', 'Default'],
                       env=env, check=True, timeout=15)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            after = windows()
            created = set(after) - set(before)
            if created:
                break
            time.sleep(0.2)
        assert len(created) == 1, f'Expected one new window; got {created}'
        assert all(after[window] == target_workspace for window in created), 'Wrong workspace'
        assert all(after.get(window) == workspace for window, workspace in before.items()), 'Existing window moved'
        assert desktops() == host_before, 'Host workspace changed'
        print('PASS: new window on selected nested workspace; existing windows and host workspace unchanged')
    finally:
        for window in created:
            subprocess.run(['wmctrl', '-ic', window], env=env, check=True)
        subprocess.run(['wmctrl', '-s', str(original_workspace)], env=env, check=True)

    # Exercise the real GTK chooser on the nested display without launching Chrome.
    subprocess.run(['/usr/bin/python3', '-c', '''
import importlib.util, sys, gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, GLib
spec = importlib.util.spec_from_file_location('helper', sys.argv[1])
helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)
def respond(response):
    for dialog in Gtk.Window.list_toplevels():
        if isinstance(dialog, Gtk.Dialog):
            for child in dialog.get_content_area().get_children():
                if isinstance(child, Gtk.ComboBoxText): child.set_active(1)
            dialog.response(response)
    return GLib.SOURCE_REMOVE
GLib.timeout_add(200, respond, Gtk.ResponseType.OK)
assert helper.choose([('Default', '日常'), ('Profile 1', '工作')]) == 'Profile 1'
GLib.timeout_add(200, respond, Gtk.ResponseType.CANCEL)
assert helper.choose([('Default', '日常'), ('Profile 1', '工作')]) is None
print('PASS: GTK profile choice and cancellation')
''', str(ROOT / 'scripts/chrome-new-window.py')], env=env, check=True, timeout=10)


if __name__ == '__main__':
    main()
