"""Offline Ed25519 verification. Only shipped public trust anchors are accepted."""
import base64
import hashlib
import json
import re
from pathlib import Path

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

PRODUCT_ID = "CAESAR POS"
LICENSE_ALGORITHM = "Ed25519"
PUBLIC_KEY_PATH = Path(__file__).resolve().with_name("license_public_key.pem")
PUBLIC_KEYRING_PATH = Path(__file__).resolve().with_name("license_public_keys.pem")
MAX_LICENSE_KEY_LENGTH = 512
LICENSE_INVALID = "LICENSE_INVALID"
LICENSE_MACHINE_MISMATCH = "LICENSE_MACHINE_MISMATCH"
LICENSE_UNTRUSTED_KEY = "LICENSE_UNTRUSTED_KEY"
LICENSE_TRUST_UNAVAILABLE = "LICENSE_TRUST_UNAVAILABLE"
_PUBLIC_PEM = re.compile(rb"-----BEGIN PUBLIC KEY-----\s+[A-Za-z0-9+/=\r\n]+-----END PUBLIC KEY-----")


def normalize_machine_id(value):
    return re.sub(r"[^A-Za-z0-9:_-]", "", str(value or "").strip()).upper()


def license_number_for(machine_id):
    normalized = normalize_machine_id(machine_id)
    return "CAESAR-" + hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:12].upper()


def license_message(machine_id, license_id, key_id=None):
    """Legacy bytes stay unchanged. Version 2 authenticates the selected key ID too."""
    document = {
        "product": PRODUCT_ID,
        "machine_id": normalize_machine_id(machine_id),
        "license_id": str(license_id or "").strip().upper(),
    }
    if key_id is not None:
        document.update(version=2, key_id=key_id)
    return json.dumps(document, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")


def public_key_path():
    """Fixed product trust anchor; environment variables never redirect trust."""
    return PUBLIC_KEY_PATH


def public_key_id(key):
    """Full SHA-256 of the raw Ed25519 public key; not a filename or license input."""
    raw = key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return hashlib.sha256(raw).hexdigest()


def parse_public_keys(pem):
    """Strict public-only PEM list. Reject garbage, private keys, RSA and duplicates."""
    blocks = list(_PUBLIC_PEM.finditer(pem))
    if not blocks or _PUBLIC_PEM.sub(b"", pem).strip():
        raise ValueError("Expected only Ed25519 PUBLIC KEY PEM blocks")
    keys = {}
    for block in blocks:
        key = serialization.load_pem_public_key(block.group())
        if not isinstance(key, Ed25519PublicKey):
            raise ValueError("Public key must be Ed25519")
        key_id = public_key_id(key)
        if key_id in keys:
            raise ValueError("Duplicate key in public key list")
        keys[key_id] = key
    return keys


def load_public_key(path=None):
    """Load one strict public PEM, for legacy anchor and release validation."""
    try:
        keys = parse_public_keys(Path(path or public_key_path()).read_bytes())
        return next(iter(keys.values())) if len(keys) == 1 else None
    except (OSError, ValueError, TypeError, UnsupportedAlgorithm):
        return None


def load_trusted_public_keys(public_key_file=None, keyring_file=None):
    """Load the fixed shipped list plus legacy anchor; explicit paths are build/test only.

    Both assets are mandatory. A corrupt or missing list fails the whole trust store
    closed, rather than silently dropping a historical signing key.
    """
    try:
        legacy = load_public_key(public_key_file or public_key_path())
        if legacy is None:
            return {}
        keys = parse_public_keys(Path(keyring_file or PUBLIC_KEYRING_PATH).read_bytes())
        keys[public_key_id(legacy)] = legacy
        return keys
    except (OSError, ValueError, TypeError, UnsupportedAlgorithm):
        return {}


def _decode_signature(text):
    if not re.fullmatch(r"[A-Za-z0-9_-]{86}", text):
        raise ValueError("Invalid signature encoding")
    signature = base64.urlsafe_b64decode(text + "==")
    if len(signature) != 64 or base64.urlsafe_b64encode(signature).decode("ascii").rstrip("=") != text:
        raise ValueError("Noncanonical signature")
    return signature


def license_error(machine_id, license_id, license_key):
    """Return a stable error code, or None. No key supplied by a license is trusted.

    v2.<key_id>.<machine_id>.<signature> uses the caller's License ID in the signed
    message. A v2 other-machine diagnosis is made only AFTER authentication.
    Legacy signatures have no embedded machine; an ID mismatch is a binding hint.
    """
    machine = normalize_machine_id(machine_id)
    number = str(license_id or "").strip().upper()
    text = str(license_key or "").strip()
    if not machine or not number or len(number) > 32 or not text or len(text) > MAX_LICENSE_KEY_LENGTH:
        return LICENSE_INVALID
    try:
        if text.startswith("v2."):
            parts = text.split(".")
            if len(parts) != 4:
                return LICENSE_INVALID
            _, key_id, signed_machine, signature_text = parts
            if not re.fullmatch(r"[0-9a-f]{64}", key_id):
                return LICENSE_INVALID
            if not signed_machine or len(signed_machine) > 128 or normalize_machine_id(signed_machine) != signed_machine:
                return LICENSE_INVALID
            signature = _decode_signature(signature_text)
            keys = load_trusted_public_keys()
            if not keys:
                return LICENSE_TRUST_UNAVAILABLE
            key = keys.get(key_id)
            if key is None:
                return LICENSE_UNTRUSTED_KEY
            key.verify(signature, license_message(signed_machine, number, key_id))
            if number != license_number_for(signed_machine):
                return LICENSE_INVALID
            return None if signed_machine == machine else LICENSE_MACHINE_MISMATCH

        signature = _decode_signature(text)
        keys = load_trusted_public_keys()
        if not keys:
            return LICENSE_TRUST_UNAVAILABLE
        if number != license_number_for(machine):
            return LICENSE_MACHINE_MISMATCH
        for key in keys.values():
            try:
                key.verify(signature, license_message(machine, number))
                return None
            except InvalidSignature:
                continue
        # No key ID exists in legacy tokens, so an unknown signer cannot be distinguished.
        return LICENSE_INVALID
    except (InvalidSignature, ValueError, TypeError):
        return LICENSE_INVALID


def verify_license_signature(machine_id, license_id, license_key):
    """Boolean compatibility API; runtime trust has no file/environment override."""
    return license_error(machine_id, license_id, license_key) is None
