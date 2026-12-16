#!/usr/bin/env python3
"""Check the compiled AntService in a sagit APK with the Android host dexdump."""
import argparse
import re
import subprocess
from pathlib import Path


def check(dump):
    methods = re.findall(
        r'\|\[[0-9a-f]+\] com\.dsi\.ant\.server\.AntService\.onCreate:\(\)V\n'
        r'((?:[0-9a-f]+:.*\n)+)', dump)
    if len(methods) != 1:
        raise ValueError("Expected one AntService.onCreate implementation")
    code = re.findall(r'\|[0-9a-f]+: (.*?)(?: //.*)?$', methods[0], re.M)
    calls = [i for i, line in enumerate(code) if '.registerReceiver:(' in line]
    if len(calls) != 2:
        raise ValueError("Expected the ANT and Bluetooth registrations")
    first, second = calls
    actions = ('com.dsi.ant.server.action.REQUEST_ENABLE',
               'com.dsi.ant.server.action.REQUEST_DISABLE')
    if not all(any(f'"{action}"' in s for s in code[:first]) for action in actions):
        raise ValueError("Missing ANT request actions")
    if not any('"android.bluetooth.adapter.action.STATE_CHANGED"' in s
               for s in code[first+1:second]):
        raise ValueError("Missing separate Bluetooth state filter")
    args = 'Landroid/content/BroadcastReceiver;Landroid/content/IntentFilter;'
    if f'.registerReceiver:({args}I)Landroid/content/Intent;' not in code[first]:
        raise ValueError("ANT requests have no explicit receiver flag")
    if f'.registerReceiver:({args})Landroid/content/Intent;' not in code[second]:
        raise ValueError("Unexpected change to protected Bluetooth registration")
    registers = re.search(r'\{(v\d+, v\d+, v\d+, v\d+)\}', code[first])
    if not registers:
        raise ValueError("Unrecognized ANT invoke instruction")
    _, receiver, _, flags = registers[1].split(', ')
    # R8 emits a field load and a constant just before this call. Check both
    # registers, rejecting unfamiliar code generation for manual inspection.
    setup = code[first-2:first]
    if not any(s.startswith(f'iget-object {receiver}, ') and
               ';.mReceiver:Landroid/content/BroadcastReceiver;' in s for s in setup):
        raise ValueError("Private flag is not bound to mReceiver")
    if not any(re.fullmatch(r'const(?:/4|/16)? ' + flags + r', #int 4', s) for s in setup):
        raise ValueError("ANT receiver must use RECEIVER_NOT_EXPORTED (0x4)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("--dexdump", default="dexdump")
    args = parser.parse_args()
    try:
        check(subprocess.check_output([args.dexdump, "-d", args.apk], text=True))
    except (OSError, subprocess.CalledProcessError, ValueError) as error:
        raise SystemExit(str(error)) from error
    print("ANT requests use RECEIVER_NOT_EXPORTED; Bluetooth registration preserved.")


if __name__ == "__main__":
    main()
