"""敏感配置加密：应用层 AES-256-GCM（可通过 SECRET_PROVIDER 扩展 KMS）。"""
from __future__ import annotations

import base64
import hashlib
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings

ENCRYPTED_PREFIX = "enc:v1:"
MASK = "••••••••"


def _load_key() -> bytes:
    """解析 32 字节密钥：优先 APP_ENCRYPTION_KEY，其次从 SECRET_KEY 派生。"""
    raw = (settings.APP_ENCRYPTION_KEY or "").strip()
    if raw:
        try:
            key = base64.b64decode(raw.encode(), altchars=b"-_", validate=False)
            if len(key) == 32:
                return key
        except Exception:
            pass
        if len(raw.encode()) == 32:
            return raw.encode()
    return hashlib.sha256(settings.SECRET_KEY.encode()).digest()


def _aesgcm() -> AESGCM:
    if settings.SECRET_PROVIDER == "kms":
        # 生产环境可在此接入云 KMS 的 envelope encryption；未配置时回退 AES 本地密钥
        pass
    return AESGCM(_load_key())


def encrypt_text(value: str) -> str:
    """加密明文，返回带版本前缀的密文。"""
    if value is None or value == "":
        return ""
    if is_encrypted(value):
        return value
    nonce = os.urandom(12)
    ciphertext = _aesgcm().encrypt(nonce, str(value).encode("utf-8"), None)
    return ENCRYPTED_PREFIX + base64.urlsafe_b64encode(nonce + ciphertext).decode()


def decrypt_text(token: str) -> str:
    """解密带前缀的密文；非密文原样返回，便于历史数据兼容。"""
    if not token:
        return ""
    if not is_encrypted(token):
        return token
    payload = base64.urlsafe_b64decode(token[len(ENCRYPTED_PREFIX):])
    plaintext = _aesgcm().decrypt(payload[:12], payload[12:], None)
    return plaintext.decode("utf-8")


def is_encrypted(value: str) -> bool:
    return isinstance(value, str) and value.startswith(ENCRYPTED_PREFIX)


def mask_value(value: str) -> str:
    """界面脱敏展示：保留长度感，不暴露真实内容。"""
    if not value:
        return ""
    return MASK
