"""Cryptographic helpers using Python stdlib (zero C-extension dependencies)."""

import base64
import hashlib
import hmac
import secrets


def hash_password(password: str) -> str:
    """Hash a password using scrypt with a random 16-byte salt."""
    salt = secrets.token_bytes(16)
    n, r, p = 16384, 8, 1
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=32)
    return f"scrypt${n}${r}${p}${base64.b64encode(salt).decode()}${base64.b64encode(derived).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored scrypt hash in constant time."""
    try:
        scheme, n_s, r_s, p_s, salt_b64, expected_b64 = stored_hash.split("$")
        if scheme != "scrypt":
            return False
        salt = base64.b64decode(salt_b64.encode())
        expected = base64.b64decode(expected_b64.encode())
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_s),
            r=int(r_s),
            p=int(p_s),
            dklen=len(expected),
        )
        return hmac.compare_digest(derived, expected)
    except Exception:
        return False


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def generate_session_token() -> str:
    return secrets.token_urlsafe(32)


def generate_reset_token() -> str:
    return secrets.token_urlsafe(32)


def generate_widget_key() -> str:
    return f"cfq_pub_{secrets.token_urlsafe(18)}"


def generate_api_key() -> tuple[str, str, str]:
    """Return (plaintext_key, prefix_for_display, sha256_hash)."""
    secret_part = secrets.token_urlsafe(24)
    full = f"cfq_live_{secret_part}"
    return full, full[:15], sha256_hex(full)


def generate_webhook_secret() -> str:
    return f"whsec_{secrets.token_urlsafe(24)}"


def sign_webhook_payload(secret: str, timestamp: int, payload_json: str) -> str:
    msg = f"{timestamp}.{payload_json}".encode("utf-8")
    digest = hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


def verify_webhook_signature(secret: str, header_value: str, payload_json: str, max_age_sec: int = 300) -> bool:
    import time

    try:
        parts = dict(item.split("=", 1) for item in header_value.split(","))
        ts = int(parts["t"])
        provided = parts["v1"]
    except Exception:
        return False
    if abs(int(time.time()) - ts) > max_age_sec:
        return False
    expected = sign_webhook_payload(secret, ts, payload_json).split("v1=")[1]
    return hmac.compare_digest(provided, expected)


def _derive_keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hmac.new(key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def encrypt_secret(plaintext: str, master_key: str) -> str:
    """Authenticated stream encryption (HMAC-SHA256 CTR + Encrypt-then-MAC)."""
    enc_key = hashlib.sha256(f"enc:{master_key}".encode("utf-8")).digest()
    mac_key = hashlib.sha256(f"mac:{master_key}".encode("utf-8")).digest()
    nonce = secrets.token_bytes(16)
    data = plaintext.encode("utf-8")
    stream = _derive_keystream(enc_key, nonce, len(data))
    ciphertext = bytes(a ^ b for a, b in zip(data, stream))
    tag = hmac.new(mac_key, nonce + ciphertext, hashlib.sha256).digest()
    return "v1$" + base64.urlsafe_b64encode(nonce + tag + ciphertext).decode("ascii")


def decrypt_secret(token: str, master_key: str) -> str:
    if not token.startswith("v1$"):
        raise ValueError("Unsupported encrypted secret format.")
    raw = base64.urlsafe_b64decode(token[3:].encode("ascii"))
    if len(raw) < 48:
        raise ValueError("Corrupted encrypted secret.")
    nonce, tag, ciphertext = raw[:16], raw[16:48], raw[48:]
    enc_key = hashlib.sha256(f"enc:{master_key}".encode("utf-8")).digest()
    mac_key = hashlib.sha256(f"mac:{master_key}".encode("utf-8")).digest()
    expected_tag = hmac.new(mac_key, nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected_tag):
        raise ValueError("Encrypted secret integrity check failed.")
    stream = _derive_keystream(enc_key, nonce, len(ciphertext))
    return bytes(a ^ b for a, b in zip(ciphertext, stream)).decode("utf-8")
