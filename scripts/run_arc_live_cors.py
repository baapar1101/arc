#!/usr/bin/env python3
"""Interactive operator launcher; run in a trusted private directory."""
import argparse
import getpass
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import warnings
import arc_live_cors_probe as probe


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true', help='Run approved live probe')
    args = parser.parse_args()
    if not args.run:
        return subprocess.call([sys.executable, '-m', 'unittest', 'test_arc_live_cors_probe', '-v'], cwd=Path(__file__).resolve().parent)
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        print('Refused: interactive operator terminal required.', file=sys.stderr)
        return 1
    output = Path.cwd() / 'arc-live-cors-result.json'
    if output.exists() or output.is_symlink():
        print('Refused: result already exists. Preserve it before running again.', file=sys.stderr)
        return 1
    try:
        socket.getaddrinfo(probe.HOST, 443)
    except OSError:
        print('Refused: Preview DNS resolution failed.', file=sys.stderr)
        return 1
    if input('Approved existing scoped credential and exact Preview target verified? Type YES: ') != 'YES':
        return 1
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            secret = getpass.getpass('Existing Automation Bypass Secret (hidden): ')
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        return 1
    if not secret or len(secret) > 4096 or any(ord(c) < 33 or ord(c) > 126 for c in secret):
        print('Refused: invalid credential format.', file=sys.stderr)
        return 1
    env = dict(os.environ)
    env['VERCEL_AUTOMATION_BYPASS_SECRET'] = secret
    env['ARC_LIVE_CORS_APPROVED'] = '1'
    try:
        child = subprocess.run([sys.executable, str(Path(__file__).resolve().with_name('arc_live_cors_probe.py'))], env=env, capture_output=True, timeout=180)
    except (OSError, subprocess.TimeoutExpired):
        print('Probe failed; no report saved.', file=sys.stderr)
        return 1
    finally:
        env.pop('VERCEL_AUTOMATION_BYPASS_SECRET', None)
        secret = None
    if child.returncode not in (0, 2):
        print('Probe refused or failed; no report saved.', file=sys.stderr)
        return 1
    try:
        receipt = json.loads(child.stdout)
        if receipt['schema'] != 'arc-live-cors-probe-v1' or receipt['host'] != probe.HOST or receipt['source_sha'] != probe.SOURCE or len(receipt['results']) != len(probe.CASES):
            raise ValueError('Unexpected receipt')
        passed = sum(x['passed'] is True for x in receipt['results'])
        if (child.returncode == 0) != (passed == len(probe.CASES)):
            raise ValueError('Inconsistent receipt')
        fd = os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            json.dump(receipt, handle, indent=2)
            handle.write('\n')
    except (OSError, ValueError, KeyError, TypeError):
        print('Could not save valid result.', file=sys.stderr)
        return 1
    print(f'{passed}/{len(probe.CASES)} HTTP cases passed. Saved arc-live-cors-result.json.')
    return child.returncode

if __name__ == '__main__':
    sys.exit(main())
