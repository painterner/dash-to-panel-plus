#!/usr/bin/python3
"""Install or restore the per-user Chrome New Window desktop action."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


def patched_desktop(text, helper):
    # Desktop Entry Exec has its own double-quote escaping, distinct from shell syntax.
    quoted = str(helper).replace('%', '%%')
    for char in ['\\', '"', '`', '$']:
        quoted = quoted.replace(char, '\\' + char)
    replacement = '/usr/bin/python3 "' + quoted + '"'
    section = re.compile(r'(\[Desktop Action new-window\]\n)(.*?)(?=\n\[|\Z)', re.S)
    match = section.search(text)
    if not match:
        raise ValueError('Chrome desktop entry has no new-window action')
    body, count = re.subn(r'^Exec=.*$', lambda _: 'Exec=' + replacement,
                         match.group(2), flags=re.M)
    if count != 1:
        raise ValueError('Expected exactly one Exec in Chrome new-window action')
    return text[:match.start(2)] + body + text[match.end(2):]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--restore', action='store_true')
    args = parser.parse_args()
    home = Path.home()
    data = Path(os.environ.get('XDG_DATA_HOME', home / '.local/share'))
    state = Path(os.environ.get('XDG_STATE_HOME', home / '.local/state')) / 'dash-to-panel-plus/chrome-window-fix'
    desktop = data / 'applications/google-chrome.desktop'
    helper = home / '.local/lib/dash-to-panel-plus/chrome-new-window.py'
    record = state / 'installed.json'
    previous = json.loads(record.read_text()) if record.exists() else None
    if args.restore:
        if not previous:
            print('No installed override to restore.')
            return
        if not desktop.exists() or hashlib.sha256(desktop.read_bytes()).hexdigest() != previous['sha256']:
            raise SystemExit('Desktop entry changed after installation; preserving it. Backup: ' + previous['backup'])
        backup = Path(previous['backup'])
        if previous['had_override']:
            shutil.copy2(backup / 'google-chrome.desktop', desktop)
        else:
            desktop.unlink()
        record.unlink()
        print('Restored the previous Chrome desktop action.')
    else:
        if previous and (not desktop.exists() or hashlib.sha256(desktop.read_bytes()).hexdigest() != previous['sha256']):
            raise SystemExit('Desktop entry changed after installation; preserving it. Review before reinstalling.')
        source = desktop if desktop.exists() else Path('/usr/share/applications/google-chrome.desktop')
        patched = patched_desktop(source.read_text(), helper)
        with tempfile.TemporaryDirectory(prefix='chrome-window-fix-') as temp:
            staged = Path(temp) / 'google-chrome.desktop'
            staged.write_text(patched)
            subprocess.run(['desktop-file-validate', str(staged)], check=True)
        state.mkdir(parents=True, exist_ok=True)
        if not previous:
            backup = state / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
            backup.mkdir(mode=0o700)
            shutil.copy2(source, backup / 'google-chrome.desktop')
            previous = {'backup': str(backup), 'had_override': desktop.exists()}
        helper.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(__file__).with_name('chrome-new-window.py'), helper)
        desktop.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=desktop.parent, prefix='.chrome-window-', delete=False) as temp:
            temp.write(patched.encode())
            staged = Path(temp.name)
        staged.chmod(0o644)
        staged.replace(desktop)
        previous['sha256'] = hashlib.sha256(desktop.read_bytes()).hexdigest()
        record.write_text(json.dumps(previous, indent=2))
        print(json.dumps({'installed': str(desktop), 'helper': str(helper),
                          'backup': previous['backup']}, indent=2))
    subprocess.run(['update-desktop-database', str(desktop.parent)], check=True)


if __name__ == '__main__':
    main()
