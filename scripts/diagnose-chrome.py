#!/usr/bin/python3
"""Read-only diagnostics for Chrome launch actions and panel workspace settings."""
import argparse
from collections import Counter
import configparser
import json
from pathlib import Path
import re
import shutil
import subprocess


def command(argv):
    try:
        result = subprocess.run(argv, capture_output=True, text=True, timeout=15)
        return {"ok": result.returncode == 0,
                "output": (result.stdout + result.stderr).strip()}
    except (OSError, subprocess.TimeoutExpired) as error:
        return {"ok": False, "output": str(error)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--since", default="30 minutes ago", help="journalctl time range")
    args = parser.parse_args()
    home = Path.home()
    extensions = home / ".local/share/gnome-shell/extensions"
    report = {"extensions": {}, "panel_settings": {}, "chrome_processes": []}
    for uuid in ["dash-to-panel@jderose9.github.com", "dash-to-panel-plus@ka.local"]:
        report["extensions"][uuid] = command(["gnome-extensions", "info", uuid])
    schema = extensions / "dash-to-panel@jderose9.github.com/schemas"
    for key in ["isolate-workspaces", "isolate-monitors", "group-apps"]:
        report["panel_settings"][key] = command([
            "gsettings", "--schemadir", str(schema), "get",
            "org.gnome.shell.extensions.dash-to-panel", key])
    candidates = [home / ".local/share/applications/google-chrome.desktop",
                  Path("/usr/local/share/applications/google-chrome.desktop"),
                  Path("/usr/share/applications/google-chrome.desktop")]
    desktop = next((path for path in candidates if path.is_file()), None)
    if desktop:
        data = configparser.ConfigParser(interpolation=None, strict=False)
        data.read(desktop)
        report["desktop_launcher"] = {"path": str(desktop), "actions": {
            section: {key: data.get(section, key, fallback="") for key in ["Name", "Exec"]}
            for section in data.sections()
            if section == "Desktop Entry" or section.startswith("Desktop Action ")}}
    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():
            continue
        try:
            if (proc / "comm").read_text().strip() != "chrome":
                continue
            # Chromium may rewrite argv into one space-separated process title.
            argv = (proc / "cmdline").read_bytes().replace(bytes([0]), b" ").split()
            if any(arg.startswith(b"--type=") for arg in argv):
                continue
            report["chrome_processes"].append({
                "pid": int(proc.name), "executable": str((proc / "exe").readlink()),
                "custom_profile": any(arg.startswith(b"--user-data-dir=") for arg in argv),
                "process": command(["ps", "-p", proc.name, "-o", "lstart=,stat=,rss="]),
                "open_fds": len(list((proc / "fd").iterdir())),
            })
        except (OSError, ValueError):
            continue  # Processes may exit during collection.
    chrome = shutil.which("google-chrome-stable")
    if chrome:
        report["installed_chrome"] = command([chrome, "--version"])
    report["resources"] = {
        "disk": command(["df", "-h", str(home), "/dev/shm"]),
        "memory": command(["free", "-h"]),
    }
    logs = command(["journalctl", "--user", "-b", "--since", args.since,
                    "--no-pager", "-o", "cat"])
    patterns = {
        "newtab_profile_error": "Requested load of chrome://newtab/ for incorrect profile type",
        "chrome_compositor_stall": "CompositorAnimationObserver is active for too long",
        "shell_workspace_animation_error": "TypeError: record is undefined",
    }
    counts = Counter()
    for line in logs["output"].splitlines():
        for name, pattern in patterns.items():
            if pattern in line and not re.search(r"tool_call|exec_command", line):
                counts[name] += 1
    # Do not print unrelated journal entries, browsing history, or page URLs.
    report["recent_errors"] = {"since": args.since, "journal_ok": logs["ok"],
                               "counts": {name: counts[name] for name in patterns}}
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
