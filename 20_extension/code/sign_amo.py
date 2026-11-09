#!/usr/bin/env python3
"""Have Mozilla sign each Firefox package as an unlisted add-on (signed, never shown in the add-on store), through the AMO API v5.

    python3 -I 20_extension/code/sign_amo.py 20_extension/output/bds-firefox-2026.11.8.xpi [20_extension/output/labor-firefox-2026.11.8.xpi ...]

Reads the API key from ~/.config/amo_api.json ({"issuer": "user:...", "secret": "..."}, mode 600; made at
https://addons.mozilla.org/developers/addon/api/key/). Writes each signed file beside its input as <name>-signed.xpi.
Each version number is signed once: a second upload of the same version is refused, and build.py dates each version.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
import zipfile

API = 'https://addons.mozilla.org/api/v5'
KEY = json.load(open(os.path.expanduser('~/.config/amo_api.json')))


def jwt():
    b = lambda d: base64.urlsafe_b64encode(json.dumps(d, separators=(',', ':')).encode()).rstrip(b'=')
    now = int(time.time())
    msg = b({'alg': 'HS256', 'typ': 'JWT'}) + b'.' + b({'iss': KEY['issuer'], 'jti': uuid.uuid4().hex, 'iat': now, 'exp': now + 240})
    sig = base64.urlsafe_b64encode(hmac.new(KEY['secret'].encode(), msg, hashlib.sha256).digest()).rstrip(b'=')
    return (msg + b'.' + sig).decode()


def call(method, path, data=None, ctype='application/json', raw=False):
    url = path if path.startswith('http') else API + path
    if isinstance(data, dict):
        data = json.dumps(data).encode()
    req = urllib.request.Request(url, data=data, method=method, headers={'Authorization': 'JWT ' + jwt(), 'Content-Type': ctype})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            body = r.read()
    except urllib.error.HTTPError as e:
        sys.exit('%s %s: HTTP %d %s' % (method, url, e.code, e.read().decode()[:800]))
    return body if raw else json.loads(body or b'{}')


def upload(xpi):
    bd = uuid.uuid4().hex
    parts = [b'--%s\r\nContent-Disposition: form-data; name="channel"\r\n\r\nunlisted\r\n' % bd.encode(),
             b'--%s\r\nContent-Disposition: form-data; name="upload"; filename="%s"\r\nContent-Type: application/x-xpinstall\r\n\r\n'
             % (bd.encode(), os.path.basename(xpi).encode()) + open(xpi, 'rb').read() + b'\r\n', b'--%s--\r\n' % bd.encode()]
    up = call('POST', '/addons/upload/', b''.join(parts), 'multipart/form-data; boundary=' + bd)
    for _ in range(60):  # Mozilla's validator takes seconds to minutes
        if up.get('processed'):
            break
        time.sleep(5)
        up = call('GET', '/addons/upload/%s/' % up['uuid'])
    if not up.get('valid'):
        sys.exit('%s failed validation: %s' % (xpi, json.dumps(up.get('validation'))[:1500]))
    return up['uuid']


def sign(xpi):
    man = json.loads(zipfile.ZipFile(xpi).read('manifest.json'))
    guid = man['browser_specific_settings']['gecko']['id']
    req = urllib.request.Request(API + '/addons/addon/%s/' % guid, headers={'Authorization': 'JWT ' + jwt()})
    try:
        a = json.load(urllib.request.urlopen(req, timeout=60))
        v = a.get('latest_unlisted_version') or {}
        if v.get('version') != man['version']:  # a version already uploaded is fetched, since Mozilla refuses it twice
            v = call('POST', '/addons/addon/%s/versions/' % guid, {'upload': upload(xpi)})
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        v = call('PUT', '/addons/addon/%s/' % guid, {'version': {'upload': upload(xpi)}})['latest_unlisted_version']
    for _ in range(120):  # signing an unlisted version is automatic, usually within minutes
        f = v.get('file') or {}
        if f.get('status') == 'public' and f.get('url'):
            out = re.sub(r'\.xpi$', '-signed.xpi', xpi)
            data = call('GET', f['url'], raw=True)
            open(out + '.tmp', 'wb').write(data)
            os.replace(out + '.tmp', out)
            print('%s %s signed: %s' % (guid, man['version'], out))
            return
        time.sleep(10)
        v = call('GET', '/addons/addon/%s/versions/%s/' % (guid, v['id']))
    sys.exit('%s %s: not signed after 20 minutes, status %s' % (guid, man['version'], (v.get('file') or {}).get('status')))


for x in sys.argv[1:]:
    sign(x)
