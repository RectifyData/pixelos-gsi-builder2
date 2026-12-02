#!/usr/bin/env python3
"""Download the donor chosen by catalog.py and verify its size and SHA256."""
import hashlib
import json
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[1]
donor = json.loads((root / 'artifacts/donor.json').read_text())
dest = root / 'downloads'
dest.mkdir(exist_ok=True)
path = dest / donor['filename']
url = donor['url']
print(f'Downloading {donor["filename"]} (Android {donor["android"]}, SDK {donor["sdk"]}) from {url}', flush=True)
result = subprocess.run([
    'curl', '--fail', '--location', '--retry', '2', '--connect-timeout', '30',
    '--max-time', '1200', '--speed-limit', '1024', '--speed-time', '60',
    '--output', str(path), url,
])
if result.returncode or path.stat().st_size != donor['size']:
    path.unlink(missing_ok=True)
    raise SystemExit(f'Donor download failed or size differs from catalog ({donor["size"]} bytes)')
with path.open('rb') as stream:
    digest = hashlib.file_digest(stream, 'sha256').hexdigest()
if digest != donor['sha256']:
    path.unlink()
    raise SystemExit(f'Donor SHA256 mismatch: {digest} != {donor["sha256"]}')
(root / 'artifacts/donor-source.json').write_text(json.dumps({'url': url, 'sha256': digest}, indent=2) + '\n')
print(f'Verified donor SHA256: {digest}', flush=True)
