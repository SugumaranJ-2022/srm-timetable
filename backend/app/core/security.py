import os
import secrets
import string
import time
import hashlib
import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple, Union
import jwt
import bcrypt
import pyotp

from backend.app.core.config import settings

# --- Password Security ---

def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            hashed_password.encode("utf-8")
        )
    except Exception:
        return False

def get_password_hash(password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


# --- Token Management ---

def create_access_token(
    subject: Union[str, Any],
    expires_delta: Optional[timedelta] = None,
    extra_claims: Optional[Dict[str, Any]] = None
) -> str:
    now = datetime.now(timezone.utc)
    if expires_delta:
        expire = now + expires_delta
    else:
        expire = now + timedelta(
            minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
        )
    now_ts = int(now.timestamp())
    to_encode = {
        "exp": expire,
        "sub": str(subject),
        "type": "access",
        "jti": secrets.token_hex(16),
        "iat": now_ts
    }
    if extra_claims:
        to_encode.update(extra_claims)
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm="HS256")
    return encoded_jwt

def create_mfa_token(email: str) -> str:
    """Creates a temporary short-lived token specifically for MFA completion."""
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=settings.MFA_TOKEN_EXPIRE_MINUTES)
    to_encode = {
        "exp": expire,
        "sub": email,
        "type": "mfa_pending",
        "jti": secrets.token_hex(16),
        "iat": int(now.timestamp())
    }
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm="HS256")


def create_refresh_token(subject: Union[str, Any], days: int = 14) -> str:
    """Creates a rotating refresh token with its own unique JTI."""
    now = datetime.now(timezone.utc)
    expire = now + timedelta(days=days)
    to_encode = {
        "exp": expire,
        "sub": str(subject),
        "type": "refresh",
        "jti": secrets.token_hex(16),
        "iat": int(now.timestamp())
    }
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm="HS256")


def verify_refresh_token(token: str) -> Optional[Dict[str, Any]]:
    """Validates a refresh token and checks it has not been revoked."""
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
        if payload.get("type") != "refresh":
            return None
        jti = payload.get("jti")
        if jti and session_revocation_manager.is_jti_revoked(jti):
            return None
        iat = payload.get("iat")
        if session_revocation_manager.is_token_revoked(iat):
            return None
        return payload
    except Exception:
        return None

def verify_mfa_token(token: str) -> Optional[str]:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
        if payload.get("type") != "mfa_pending":
            return None
        return payload.get("sub")
    except Exception:
        return None

def generate_secure_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)

def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

def generate_otp(length: int = 6) -> str:
    """Cryptographically secure numeric OTP."""
    digits = string.digits
    return "".join(secrets.choice(digits) for _ in range(length))


# --- Server-Side CAPTCHA Management ---

class ServerCaptchaStore:
    def __init__(self):
        # captcha_id -> (code, expire_timestamp)
        self._store: Dict[str, Tuple[str, float]] = {}

    def generate(self, length: int = 5, ttl_seconds: int = 60) -> Tuple[str, str]:
        self._cleanup()
        # Mix of numbers and uppercase letters (avoiding ambiguous chars: 0/O, 1/I)
        chars = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
        code = "".join(secrets.choice(chars) for _ in range(length))
        captcha_id = secrets.token_hex(16)
        self._store[captcha_id] = (code, time.time() + ttl_seconds)
        return captcha_id, code

    def validate(self, captcha_id: str, input_code: str) -> bool:
        self._cleanup()
        if not captcha_id or not input_code:
            return False
        
        stored = self._store.pop(captcha_id, None)  # Single-use: immediately consumed
        if not stored:
            return False
        
        code, expires_at = stored
        if time.time() > expires_at:
            return False
        
        return code.strip().upper() == input_code.strip().upper()

    def _cleanup(self):
        now = time.time()
        expired = [cid for cid, (_, exp) in self._store.items() if now > exp]
        for cid in expired:
            self._store.pop(cid, None)

captcha_store = ServerCaptchaStore()


# --- Sliding Window Rate Limiter ---

class SlidingWindowRateLimiter:
    def __init__(self):
        # key -> list of failure timestamps
        self._failures: Dict[str, List[float]] = {}
        # key -> lockout timestamp
        self._lockouts: Dict[str, float] = {}

    def is_locked(self, key: str) -> Tuple[bool, int]:
        now = time.time()
        lockout = self._lockouts.get(key, 0)
        if now < lockout:
            return True, int(lockout - now)
        return False, 0

    def record_failure(
        self,
        key: str,
        max_attempts: int = settings.RATE_LIMIT_LOGIN_ATTEMPTS,
        window_seconds: int = settings.RATE_LIMIT_WINDOW_SECONDS,
        lockout_seconds: int = settings.LOCKOUT_DURATION_SECONDS
    ) -> Tuple[bool, int, int]:
        """
        Records a failed attempt.
        Returns: (is_locked_now, remaining_seconds, total_recent_failures)
        """
        now = time.time()
        history = self._failures.setdefault(key, [])
        # Prune old failures outside window
        history = [t for t in history if now - t < window_seconds]
        history.append(now)
        self._failures[key] = history

        recent_failures = len(history)
        if recent_failures >= max_attempts:
            self._lockouts[key] = now + lockout_seconds
            return True, lockout_seconds, recent_failures
        
        return False, 0, recent_failures

    def record_success(self, key: str):
        self._failures.pop(key, None)
        self._lockouts.pop(key, None)

    def clear_all(self):
        self._failures.clear()
        self._lockouts.clear()

rate_limiter = SlidingWindowRateLimiter()


# --- TOTP Multi-Factor Authentication Helpers ---

class TOTPHelper:
    @staticmethod
    def generate_secret() -> str:
        return pyotp.random_base32()

    @staticmethod
    def get_provisioning_uri(secret: str, email: str) -> str:
        totp = pyotp.TOTP(secret)
        return totp.provisioning_uri(name=email, issuer_name=settings.MFA_ISSUER)

    @staticmethod
    def generate_current_code(secret: str) -> str:
        totp = pyotp.TOTP(secret)
        return totp.now()

    @staticmethod
    def verify_code(secret: str, code: str, valid_window: int = 1) -> bool:
        if not secret or not code:
            return False
        totp = pyotp.TOTP(secret)
        return bool(totp.verify(code.strip(), valid_window=valid_window))

    @staticmethod
    def generate_recovery_codes(count: int = 8) -> Tuple[List[str], str]:
        """Generates plain recovery codes and their hashed JSON representation."""
        plain_codes = [secrets.token_hex(4).upper() + "-" + secrets.token_hex(4).upper() for _ in range(count)]
        hashed_codes = [hash_token(c) for c in plain_codes]
        return plain_codes, json.dumps(hashed_codes)

    @staticmethod
    def verify_and_consume_recovery_code(hashed_codes_json: Optional[str], input_code: str) -> Tuple[bool, Optional[str]]:
        if not hashed_codes_json or not input_code:
            return False, hashed_codes_json
        try:
            hashes = json.loads(hashed_codes_json)
            if isinstance(hashes, str):
                hashes = json.loads(hashes)
            if not isinstance(hashes, list):
                return False, hashed_codes_json
        except Exception:
            return False, hashed_codes_json
        
        target_hash = hash_token(input_code.strip())
        if target_hash in hashes:
            hashes.remove(target_hash)
            return True, json.dumps(hashes)
        return False, hashed_codes_json


# --- IP Blocklist Management (SOC) ---

class IPBlocklistManager:
    def __init__(self):
        # ip -> {"reason": str, "blocked_at": str, "expires_at": Optional[str]}
        self._blocked_ips: Dict[str, Dict[str, Any]] = {}

    def block_ip(self, ip: str, reason: str = "Admin Manual Lockout", duration_hours: int = 24) -> Dict[str, Any]:
        clean_ip = ip.strip()
        blocked_at = datetime.utcnow().isoformat()
        expires_at = (datetime.utcnow() + timedelta(hours=duration_hours)).isoformat()
        info = {
            "ip": clean_ip,
            "reason": reason,
            "blocked_at": blocked_at,
            "expires_at": expires_at
        }
        self._blocked_ips[clean_ip] = info
        return info

    def unblock_ip(self, ip: str) -> bool:
        clean_ip = ip.strip()
        if clean_ip in self._blocked_ips:
            del self._blocked_ips[clean_ip]
            return True
        return False

    def is_blocked(self, ip: str) -> bool:
        clean_ip = ip.strip()
        if clean_ip in self._blocked_ips:
            info = self._blocked_ips[clean_ip]
            # Check expiration
            exp = datetime.fromisoformat(info["expires_at"])
            if exp < datetime.utcnow():
                del self._blocked_ips[clean_ip]
                return False
            return True
        return False

    def get_blocked_ips(self) -> List[Dict[str, Any]]:
        # Clean expired
        now = datetime.utcnow()
        expired = [ip for ip, data in self._blocked_ips.items() if datetime.fromisoformat(data["expires_at"]) < now]
        for ip in expired:
            del self._blocked_ips[ip]
        return list(self._blocked_ips.values())

    def clear_all(self):
        self._blocked_ips.clear()

ip_blocklist_manager = IPBlocklistManager()


# --- Global Session Revocation (Kill Switch) ---

class SessionRevocationManager:
    def __init__(self):
        self._revocation_epoch: float = 0.0
        self._revoked_jtis: set = set()

    def revoke_all_sessions(self) -> float:
        self._revocation_epoch = datetime.now(timezone.utc).timestamp()
        return self._revocation_epoch

    def revoke_jti(self, jti: str):
        if jti:
            self._revoked_jtis.add(jti)

    def is_jti_revoked(self, jti: Optional[str]) -> bool:
        return bool(jti and jti in self._revoked_jtis)

    def is_token_revoked(self, iat: Optional[int]) -> bool:
        if not iat or self._revocation_epoch <= 0:
            return False
        return float(iat) < self._revocation_epoch

    def clear_all(self):
        self._revocation_epoch = 0.0
        self._revoked_jtis.clear()

session_revocation_manager = SessionRevocationManager()



