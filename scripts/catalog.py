#!/usr/bin/env python3
"""List and resolve PixelOS donor builds from the official updater catalog.

The catalog keeps one JSON file per device on each Android branch. Two
layouts exist: a list of build groups with per-file entries (seventeen), and
a {"response": [...]} wrapper with flat entries (fifteen, sixteen). Both are
normalized here. Branch names are not trusted for the Android version: the
build's own version string wins, and the donor's SDK is verified again after
extraction in build.py.
"""
import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / 'artifacts'
CATALOG = json.loads((ROOT / 'sources.json').read_text())['pixelos_catalog']
BRANCHES = {name: int(major) for name, major in CATALOG['branches'].items()}
ANDROID_TO_SDK = {15: 35, 16: 36, 17: 37}
DEVICE_RE = re.compile(r'^[a-z0-9_]+$')
SHA256_RE = re.compile(r'^[0-9a-f]{64}$')


def fetch(branch, device):
    url = f"{CATALOG['raw_base']}/{branch}/API/updater/{device}.json"
    try:
        with urllib.request.urlopen(url, timeout=60) as response:
            body = response.read()
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return url, None
        raise
    ARTIFACTS.joinpath('catalog').mkdir(parents=True, exist_ok=True)
    ARTIFACTS.joinpath('catalog', f'{branch}-{device}.json').write_bytes(body)
    return url, body


def major_version(version, fallback):
    match = re.match(r'\s*(\d+)', str(version or ''))
    return int(match.group(1)) if match else fallback


def entries(data, url):
    if isinstance(data, dict) and 'response' in data:
        for item in data['response']:
            yield {
                'filename': item['filename'], 'url': item['url'], 'sha256': item['id'],
                'size': item['size'], 'version': item.get('version'),
                'datetime': item.get('datetime'), 'sdk': None,
            }
    elif isinstance(data, list):
        for group in data:
            for item in group.get('files', []):
                yield {
                    'filename': item['filename'], 'url': item['url'], 'sha256': item['sha256'],
                    'size': item['size'], 'version': group.get('version'),
                    'datetime': group.get('datetime'), 'sdk': item.get('os_sdk_level'),
                }
    else:
        raise SystemExit(f'Unrecognized catalog layout: {url}')


def load_builds(device):
    if not DEVICE_RE.match(device):
        raise SystemExit(f'Invalid device codename: {device!r}')
    builds = {}
    for branch, branch_android in BRANCHES.items():
        url, body = fetch(branch, device)
        if body is None:
            print(f'{branch}: no {device}.json')
            continue
        for entry in entries(json.loads(body), url):
            if not entry['url'].startswith('https://') or not SHA256_RE.match(entry['sha256']):
                print(f'{branch}: skipping {entry["filename"]} (bad URL or hash)')
                continue
            android = major_version(entry['version'], branch_android)
            sdk = ANDROID_TO_SDK.get(android)
            if sdk is None:
                print(f'{branch}: skipping {entry["filename"]} (Android {android} not supported)')
                continue
            if entry['sdk'] is not None and int(entry['sdk']) != sdk:
                print(f'{branch}: skipping {entry["filename"]} (catalog SDK {entry["sdk"]} != {sdk})')
                continue
            build = {
                'device': device, 'branch': branch, 'filename': entry['filename'],
                'url': entry['url'], 'sha256': entry['sha256'], 'size': int(entry['size']),
                'android': android, 'sdk': sdk, 'datetime': int(entry['datetime'] or 0),
            }
            # The same file can be listed on more than one branch; keep the first.
            builds.setdefault(build['sha256'], build)
    if not builds:
        raise SystemExit(f'No usable PixelOS builds listed for device {device!r}')
    return sorted(builds.values(), key=lambda b: (-b['datetime'], b['filename']))


def select(builds, android, build):
    pool = [
        b for b in builds
        if (android == 'any' or b['android'] == int(android))
        and (build in ('', 'latest') or build in (b['filename'], b['sha256']))
    ]
    if not pool:
        raise SystemExit(f'No catalog build matches android={android} build={build}')
    return max(pool, key=lambda b: (b['datetime'], b['filename']))


def cmd_list(args):
    builds = load_builds(args.device)
    ARTIFACTS.mkdir(exist_ok=True)
    (ARTIFACTS / 'catalog-builds.json').write_text(json.dumps(builds, indent=2) + '\n')
    print(f'{"Android":<8}{"Branch":<11}{"Size (GiB)":<12}Filename')
    for b in builds:
        print(f'{b["android"]:<8}{b["branch"]:<11}{b["size"] / 1024**3:<12.2f}{b["filename"]}')


def cmd_resolve(args):
    builds = load_builds(args.device)
    chosen = select(builds, args.android, args.build)
    ARTIFACTS.mkdir(exist_ok=True)
    (ARTIFACTS / 'donor.json').write_text(json.dumps(chosen, indent=2) + '\n')
    print(f'Selected: Android {chosen["android"]} (SDK {chosen["sdk"]}) {chosen["filename"]}')
    print(f'Source: {chosen["url"]}')
    print(f'SHA256: {chosen["sha256"]}')


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    listing = sub.add_parser('list', help='print every usable catalog build for a device')
    listing.add_argument('--device', required=True)
    listing.set_defaults(func=cmd_list)
    resolve = sub.add_parser('resolve', help='pick one build and write artifacts/donor.json')
    resolve.add_argument('--device', required=True)
    resolve.add_argument('--android', default='any', choices=['any', '15', '16', '17'])
    resolve.add_argument('--build', default='latest', help='"latest", an exact filename, or a SHA256')
    resolve.set_defaults(func=cmd_resolve)
    args = parser.parse_args()
    args.func(args)


if __name__ == '__main__':
    sys.exit(main())
