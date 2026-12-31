"""One-time transport of confirmed takes to a disposable hosted runner.

The local archive never includes credentials, original video IDs or file paths.
Only the public key and authenticated ciphertext cross the repository boundary.
The run reads the pinned SHA-256 for the exact payload before extracting any bytes.
"""
import base64
import hashlib
import json
import os
import re
import sys
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import x25519
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


def check(x):
    if not x:
        raise ValueError('Batch verification failed')


def public(key):
    return key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)


def derive(key, peer, context):
    secret = key.exchange(x25519.X25519PublicKey.from_public_bytes(peer))
    return HKDF(algorithm=hashes.SHA256(),length=32,salt=None,info=b'korea-shorts/redub/v1/'+context).derive(secret)


def pack(folder):
    takes=[]
    for p in sorted(folder.glob('*.json')):
        r=json.loads(p.read_text())
        raw=Path(r['wav']).read_bytes()
        check(hashlib.sha256(raw).hexdigest()==r['sha256'])
        take={k:r[k] for k in ('source','speechHash','sha256','timings','voice_id')}
        # Old receipts must still pack byte-for-byte for an archive check.
        if 'profile' in r:
            check(re.fullmatch('[0-9a-f]{64}',r['profile']))
            take['profile']=r['profile']
        take['audio']=base64.b64encode(raw).decode()
        takes.append(take)
    check(1<=len(takes)<=3 and len({t['source'] for t in takes})==len(takes))
    return json.dumps(takes,separators=(',',':'),sort_keys=True).encode()


def seal(data,peer):
    client=x25519.X25519PrivateKey.generate()
    nonce=os.urandom(12)
    context=public(client)+peer
    return public(client)+nonce+AESGCM(derive(client,peer,context)).encrypt(nonce,data,context)


def unseal(data,receiver):
    peer,nonce=data[:32],data[32:44]
    context=peer+public(receiver)
    return AESGCM(derive(receiver,peer,context)).decrypt(nonce,data[44:],context)


def make_key(path):
    private=x25519.X25519PrivateKey.generate()
    with path.open('xb') as f:
        f.write(private.private_bytes(serialization.Encoding.Raw,serialization.PrivateFormat.Raw,serialization.NoEncryption()))
    return public(private).hex()


def receive(src,secret,folder,expected):
    check(src.stat().st_size < 50_000_000)
    private=x25519.X25519PrivateKey.from_private_bytes(secret.read_bytes())
    payload=unseal(src.read_bytes(),private)
    check(hashlib.sha256(payload).hexdigest()==expected)
    folder.mkdir(mode=0o700)
    for obj in json.loads(payload):
        key=obj['source']
        check(re.fullmatch('[0-9a-f]{64}',key))
        wav=base64.b64decode(obj.pop('audio'),validate=True)
        check(hashlib.sha256(wav).hexdigest()==obj['sha256'])
        (folder/(key+'.wav')).write_bytes(wav)
        (folder/(key+'.json')).write_text(json.dumps(obj))


if __name__=='__main__':
    os.umask(0o077)
    op=sys.argv[1]
    if op=='key':
        print('recipient='+make_key(Path(sys.argv[2])))
    elif op=='seal':
        data=pack(Path(sys.argv[2]))
        check(hashlib.sha256(data).hexdigest()==sys.argv[5])
        with Path(sys.argv[4]).open('xb') as dest:
            dest.write(seal(data,bytes.fromhex(sys.argv[3])))
    elif op=='receive':
        receive(Path(sys.argv[2]),Path(sys.argv[3]),Path('queue/audio'),sys.argv[4])
    else:
        raise ValueError('Unknown transport mode')
