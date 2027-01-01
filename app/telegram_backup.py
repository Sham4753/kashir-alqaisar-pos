"""Telegram transport and portable envelope-encrypted CAESAR backups."""
from __future__ import annotations
import base64, hashlib, json, logging, os, queue, secrets, struct, threading, time, urllib.parse, urllib.request, zipfile
from pathlib import Path
LOGGER = logging.getLogger("caesar.telegram")
MAX_PART_BYTES = 44 * 1024 * 1024
TOKEN_FILENAME = ".telegram_bot_token"
MAGIC = b"CAESAR-TG2\0"
AAD = b"CAESAR-TELEGRAM-ENVELOPE-v2"


def normalize_recovery_code(value):
    """Normalize codes copied from RTL UIs and older restore instructions."""
    value = str(value or '').upper()
    return ''.join(value.split()).translate(str.maketrans('', '', '\u200f\u200e\u202a\u202b\u202c\u202d\u202e-'))


def _b64(data): return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")
def _recovery_code(): return base64.b32encode(secrets.token_bytes(16)).decode("ascii").rstrip("=")
def _unb64(value): return base64.urlsafe_b64decode(str(value) + "=" * (-len(str(value)) % 4))
def token_path(vault_dir): return os.path.join(vault_dir, TOKEN_FILENAME)
def store_token(vault_dir, token):
    token=str(token or '').strip()
    if not token or len(token)>256 or ':' not in token: raise ValueError('توكن تيليغرام غير صالح')
    path=token_path(vault_dir); tmp=path+'.tmp'; Path(tmp).write_text(token, encoding='utf-8')
    try: os.chmod(tmp, 0o600)
    except OSError: pass
    os.replace(tmp,path)
def read_token(vault_dir):
    try: return Path(token_path(vault_dir)).read_text(encoding='utf-8').strip()
    except OSError: return ''
def clear_token(vault_dir):
    try: os.remove(token_path(vault_dir))
    except FileNotFoundError: pass


def _api(token, method, fields=None, timeout=10):
    if not token: raise ValueError('لم يتم ربط توكن تيليغرام')
    req=urllib.request.Request('https://api.telegram.org/bot'+token+'/'+method, data=urllib.parse.urlencode(fields or {}).encode(), method='POST')
    with urllib.request.urlopen(req, timeout=timeout) as response: payload=json.loads(response.read().decode())
    if not payload.get('ok'): raise RuntimeError(str(payload.get('description') or 'فشل اتصال تيليغرام'))
    return payload.get('result')
def get_me(token): return _api(token,'getMe')
def get_updates(token, offset=None):
    fields={'timeout':0,'allowed_updates':json.dumps(['message'])}
    if offset is not None: fields['offset']=int(offset)
    return _api(token,'getUpdates',fields)
def send_message(token, chat_id, text): return _api(token,'sendMessage',{'chat_id':str(chat_id),'text':str(text)[:4096]})
def send_document(token, chat_id, path, caption=''):
    boundary='----CAESAR'+secrets.token_hex(12); chunks=[]
    def field(name,value): chunks.append((f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n').encode())
    field('chat_id',chat_id)
    if caption: field('caption',caption[:1024])
    chunks.append((f'--{boundary}\r\nContent-Disposition: form-data; name="document"; filename="{os.path.basename(path)}"\r\nContent-Type: application/octet-stream\r\n\r\n').encode()+Path(path).read_bytes()+b'\r\n')
    chunks.append((f'--{boundary}--\r\n').encode())
    req=urllib.request.Request('https://api.telegram.org/bot'+token+'/sendDocument',data=b''.join(chunks),method='POST',headers={'Content-Type':f'multipart/form-data; boundary={boundary}'})
    with urllib.request.urlopen(req,timeout=60) as response: result=json.loads(response.read().decode())
    if not result.get('ok'): raise RuntimeError(str(result.get('description') or 'فشل إرسال النسخة'))
    return result.get('result')


def initialize_envelope():
    """Return public-only vault metadata and a one-time printable recovery code."""
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    from cryptography.hazmat.primitives import hashes
    code=_recovery_code()
    salt=secrets.token_bytes(16)
    private=Scrypt(salt=salt,length=32,n=2**15,r=8,p=1).derive(code.encode())
    public=X25519PrivateKey.from_private_bytes(private).public_key().public_bytes_raw()
    return {'public_key':_b64(public),'kdf_salt':_b64(salt),'public_fingerprint':hashlib.sha256(public).hexdigest(),'recovery_code':code}


def _derive_private(code, salt):
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    return Scrypt(salt=salt,length=32,n=2**15,r=8,p=1).derive(normalize_recovery_code(code).encode())


def encrypt_backup(files, output_path, recipient_public, kdf_salt):
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from io import BytesIO
    raw=BytesIO()
    with zipfile.ZipFile(raw,'w',zipfile.ZIP_DEFLATED) as archive:
        for name,content in files.items(): archive.writestr(name,content)
    content=raw.getvalue(); content_hash=hashlib.sha256(content).hexdigest()
    recipient=X25519PublicKey.from_public_bytes(_unb64(recipient_public)); ephemeral=X25519PrivateKey.generate()
    shared=ephemeral.exchange(recipient); wrap_key=HKDF(algorithm=hashes.SHA256(),length=32,salt=None,info=AAD).derive(shared)
    aes_key=os.urandom(32); wrap_nonce=os.urandom(12); payload_nonce=os.urandom(12)
    wrapped=AESGCM(wrap_key).encrypt(wrap_nonce,aes_key,AAD)
    payload=AESGCM(aes_key).encrypt(payload_nonce,content,AAD)
    header={'version':2,'kdf_salt':kdf_salt,'recipient_fingerprint':hashlib.sha256(recipient.public_bytes_raw()).hexdigest(),'ephemeral_public':_b64(ephemeral.public_key().public_bytes_raw()),'wrap_nonce':_b64(wrap_nonce),'wrapped_key':_b64(wrapped),'payload_nonce':_b64(payload_nonce),'content_sha256':content_hash}
    encoded=json.dumps(header,separators=(',',':')).encode(); Path(output_path).write_bytes(MAGIC+struct.pack('>I',len(encoded))+encoded+payload)
    return output_path


def decrypt_backup(input_path, recovery_code):
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from io import BytesIO
    raw=Path(input_path).read_bytes()
    if not raw.startswith(MAGIC): raise ValueError('صيغة النسخة المشفرة غير معروفة')
    size=struct.unpack('>I',raw[len(MAGIC):len(MAGIC)+4])[0]; start=len(MAGIC)+4; header=json.loads(raw[start:start+size]); payload=raw[start+size:]
    private=X25519PrivateKey.from_private_bytes(_derive_private(recovery_code,_unb64(header['kdf_salt'])))
    ephemeral=X25519PublicKey.from_public_bytes(_unb64(header['ephemeral_public']))
    shared=private.exchange(ephemeral); wrap_key=HKDF(algorithm=hashes.SHA256(),length=32,salt=None,info=AAD).derive(shared)
    aes_key=AESGCM(wrap_key).decrypt(_unb64(header['wrap_nonce']),_unb64(header['wrapped_key']),AAD)
    content=AESGCM(aes_key).decrypt(_unb64(header['payload_nonce']),payload,AAD)
    if hashlib.sha256(content).hexdigest()!=header['content_sha256']: raise ValueError('فشل التحقق من بصمة النسخة')
    with zipfile.ZipFile(BytesIO(content)) as archive: return {name:archive.read(name) for name in archive.namelist()}


def create_plain_zip(files, output_path):
    """Create the default unencrypted portable backup ZIP."""
    with zipfile.ZipFile(output_path, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(str(name), content)
    return output_path


def read_plain_zip(input_path):
    """Read a normal backup ZIP without ever treating it as an envelope."""
    with zipfile.ZipFile(input_path) as archive:
        bad = archive.testzip()
        if bad:
            raise ValueError(f'ملف ZIP تالف: {bad}')
        return {name: archive.read(name) for name in archive.namelist()}


def is_encrypted_backup(input_path):
    try:
        with open(input_path, 'rb') as handle:
            return handle.read(len(MAGIC)) == MAGIC
    except OSError:
        return False


def split_file(path,directory,max_bytes=MAX_PART_BYTES):
    if os.path.getsize(path)<=max_bytes:return [path]
    result=[]
    with open(path,'rb') as source:
        index=1
        while chunk:=source.read(max_bytes):
            part=os.path.join(directory,f'{os.path.basename(path)}.part{index:03d}')
            Path(part).write_bytes(chunk); result.append(part); index+=1
    return result


def assemble_parts(directory, prefix):
    """Assemble .partNNN files in numeric order, returning a temporary path."""
    import tempfile
    root = Path(directory)
    parts = sorted(root.glob(str(prefix) + '.part[0-9][0-9][0-9]'))
    if not parts:
        candidate = root / str(prefix)
        return str(candidate) if candidate.is_file() else None
    fd, output = tempfile.mkstemp(prefix='.assembled_', suffix='.caesar.enc', dir=str(root))
    os.close(fd)
    try:
        with open(output, 'wb') as target:
            for part in parts:
                with open(part, 'rb') as source:
                    for chunk in iter(lambda: source.read(1024 * 1024), b''):
                        target.write(chunk)
        return output
    except Exception:
        try: os.unlink(output)
        except OSError: pass
        raise

class RetryQueue:
    def __init__(self,sender,max_attempts=4,on_exhausted=None,retry_delay=None):
        self.sender,self.max_attempts=sender,max_attempts
        self.on_exhausted=on_exhausted
        self.retry_delay=retry_delay or (lambda attempt: min(30, 2 ** attempt))
        self.items=queue.Queue(); self._pending_keys=set(); self._pending_lock=threading.Lock()
        threading.Thread(target=self._run,name='caesar-telegram',daemon=True).start()
    def _key(self,job):
        return ('date', str(job.get('date'))) if isinstance(job, dict) and job.get('date') else ('object', id(job))
    def submit(self,job):
        key=self._key(job)
        with self._pending_lock:
            if key in self._pending_keys:
                return False
            self._pending_keys.add(key)
        self.items.put((job,0,key)); return True
    def _run(self):
        while True:
            job,attempt,key=self.items.get()
            try:self.sender(job)
            except Exception:
                if attempt+1<self.max_attempts:
                    time.sleep(self.retry_delay(attempt)); self.items.put((job,attempt+1,key))
                else:
                    LOGGER.warning('فشلت مهمة تيليغرام بعد إعادة المحاولة')
                    with self._pending_lock: self._pending_keys.discard(key)
                    if self.on_exhausted:
                        try: self.on_exhausted(job)
                        except Exception: LOGGER.warning('تعذر تسجيل استنفاد مهمة تيليغرام', exc_info=True)
            else:
                with self._pending_lock: self._pending_keys.discard(key)
            finally:self.items.task_done()
