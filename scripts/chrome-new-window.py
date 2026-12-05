#!/usr/bin/python3
"""Choose a Chrome profile, then explicitly create a new browser window."""
import argparse
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys


def profiles_at(user_data):
    state = json.loads((user_data / 'Local State').read_text())
    profiles = []
    for directory, details in state.get('profile', {}).get('info_cache', {}).items():
        if (not directory or directory in {'.', '..'} or
                Path(directory).name != directory or details.get('is_omitted')):
            continue
        if not (user_data / directory).is_dir():
            continue
        profiles.append((directory, str(details.get('name') or directory)))
    return sorted(profiles, key=lambda item: (item[1].casefold(), item[0]))


def current_workspace():
    try:
        result = subprocess.run(['wmctrl', '-d'], capture_output=True,
                                text=True, timeout=3, check=True)
        return next(int(line.split()[0]) for line in result.stdout.splitlines()
                    if line.split()[1] == '*')
    except (OSError, subprocess.SubprocessError, StopIteration, IndexError, ValueError):
        return -1


def launch_argv(user_data, profile):
    return ['/usr/bin/google-chrome-stable', '--user-data-dir=' + str(user_data),
            '--profile-directory=' + profile, '--new-window']


def launch(user_data, profile, workspace):
    from gi.repository import Gdk, Gio
    # Gio parses shell-style quoting; literal percent signs must survive Exec expansion.
    command = ' '.join(shlex.quote(arg.replace('%', '%%'))
                       for arg in launch_argv(user_data, profile))
    app = Gio.AppInfo.create_from_commandline(command, 'Google Chrome',
                                            Gio.AppInfoCreateFlags.SUPPORTS_STARTUP_NOTIFICATION)
    context = Gdk.Display.get_default().get_app_launch_context()
    context.set_desktop(workspace)
    context.set_timestamp(Gdk.CURRENT_TIME)
    app.launch([], context)


def choose(profiles):
    from gi.repository import Gtk
    dialog = Gtk.Dialog(title='新建 Chrome 窗口')
    dialog.set_default_size(440, 180)
    dialog.set_icon_name('google-chrome')
    dialog.add_button('取消', Gtk.ResponseType.CANCEL)
    dialog.add_button('新建窗口', Gtk.ResponseType.OK)
    dialog.set_default_response(Gtk.ResponseType.OK)
    box = dialog.get_content_area()
    box.set_border_width(20)
    box.set_spacing(16)
    box.pack_start(Gtk.Label(label='选择个人资料', xalign=0), False, False, 0)
    combo = Gtk.ComboBoxText()
    names = [name for _, name in profiles]
    for directory, name in profiles:
        combo.append(directory, f'{name} ({directory})' if names.count(name) > 1 else name)
    combo.set_active(0)
    box.pack_start(combo, False, False, 0)
    dialog.show_all()
    response = dialog.run()
    selected = combo.get_active_id() if response == Gtk.ResponseType.OK else None
    dialog.destroy()
    return selected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--user-data-dir', type=Path,
                        default=Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home() / '.config'))) / 'google-chrome')
    parser.add_argument('--profile', help='Existing profile directory; skips the chooser')
    args = parser.parse_args()
    import gi
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gtk
    Gtk.init(None)
    try:
        profiles = profiles_at(args.user_data_dir)
        if not profiles:
            raise ValueError('没有找到 Chrome 个人资料。请先正常启动 Chrome 并完成个人资料设置。')
        workspace = current_workspace()
        if args.profile:
            if args.profile not in dict(profiles):
                raise ValueError('指定的 Chrome 个人资料不存在。')
            profile = args.profile
        else:
            profile = profiles[0][0] if len(profiles) == 1 else choose(profiles)
        if profile is not None:
            launch(args.user_data_dir.resolve(), profile, workspace)
    except Exception as error:
        print(str(error), file=sys.stderr)
        dialog = Gtk.MessageDialog(message_type=Gtk.MessageType.ERROR,
                                   buttons=Gtk.ButtonsType.CLOSE,
                                   text='无法新建 Chrome 窗口')
        dialog.format_secondary_text(str(error))
        dialog.run()
        dialog.destroy()
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
