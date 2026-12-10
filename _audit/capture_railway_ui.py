"""
Ready-to-run Railway UI capture script (Fact 4 / ui_5_5_railway.png).
Run ONLY after the user pushes the updated app.js to GitHub/Railway and confirms deployment.
"""
import base64
import hashlib
import json
import os
import pathlib
import socket
import struct
import subprocess
import tempfile
import time
import urllib.request
from datetime import datetime

RAILWAY_API = 'https://textsense-api-production.up.railway.app'
FRONTEND_URL = 'https://tthanh1425-arch.github.io/TESTSENSE/'
FIG_DIR = pathlib.Path('02_BAO_CAO/figures')
EDGE_EXE = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
CDP_PORT = 9235


def check_railway_ready():
    with urllib.request.urlopen(f'{RAILWAY_API}/api/health', timeout=15) as r:
        health = json.loads(r.read().decode('utf-8'))
    print('Railway /api/health:', json.dumps(health, indent=2, ensure_ascii=False))
    assert health.get('model_loaded') is True, 'Railway model not loaded!'
    assert abs(float(health.get('threshold', 0)) - 0.18811216011696025) < 1e-6, 'Threshold mismatch!'
    # Check GitHub Pages app.js contains the fix (row.Model)
    with urllib.request.urlopen(f'{FRONTEND_URL}app.js', timeout=15) as r:
        js_txt = r.read().decode('utf-8')
    assert 'row.Model' in js_txt, 'GitHub Pages app.js does NOT have row.Model fix yet!'
    print('GitHub Pages app.js verified (contains row.Model fix).')
    return health


if __name__ == '__main__':
    print('Checking Railway & GitHub Pages readiness before capture...')
    check_railway_ready()
    print('Ready! Launch Edge CDP to capture ui_5_5_railway.png (same sentences as local UI: label 1 "You stupid racist trash get out of here" and label 0 "Black history month exhibit opens at the city museum this weekend").')
