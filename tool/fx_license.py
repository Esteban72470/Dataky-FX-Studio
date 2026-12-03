"""Verify offline activation for builds containing a commercial public key."""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import re
import tempfile
import time

PRODUCT = "dataky-fx-studio"
PUBLIC_KEY_FILE = "license-public.key"
ROOT = Path(__file__).resolve().parent.parent
MAX_CODE = 2048
REQUIRED = "Activez DataKy FX Studio dans l’éditeur Windows, puis réessayez."


class LicenseError(ValueError):
    pass


def encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def decode(value: str) -> bytes:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise ValueError("Invalid base64url")
    result = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    if encode(result) != value:
        raise ValueError("Non-canonical base64url")
    return result


def product_key(path: Path) -> bytes:
    data = path.read_bytes()
    if len(data) != 32:
        raise LicenseError("La clé publique de cette édition est invalide.")
    return data


class License:
    def __init__(self, root: Path = ROOT, state_root: Path | None = None):
        self.public_path = root / PUBLIC_KEY_FILE
        if state_root is None:
            local = os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share"
            state_root = Path(local) / "DatakyFXStudio" / "licenses"
        self.state_root = state_root

    def _installed_path(self, public: bytes) -> Path:
        return self.state_root / (public.hex() + ".key")

    def _verify(self, public: bytes, code: str) -> dict:
        try:
            from cryptography.exceptions import InvalidSignature
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        except ImportError as error:
            raise LicenseError("Le composant de vérification des licences est absent.") from error
        try:
            if not isinstance(code, str) or len(code) > MAX_CODE:
                raise ValueError("Invalid code")
            prefix, payload, signature = code.split(".")
            if prefix != "DKFX1":
                raise ValueError("Invalid version")
            body = decode(payload)
            Ed25519PublicKey.from_public_bytes(public).verify(decode(signature), body)
            claims = json.loads(body)
            if not isinstance(claims, dict) or set(claims) != {"product", "id", "expires"}:
                raise ValueError("Invalid claims")
            if claims["product"] != PRODUCT or not re.fullmatch(r"[0-9a-f]{32}", claims["id"]):
                raise ValueError("Invalid product or id")
            expires = claims["expires"]
            if expires is not None and type(expires) is not int:
                raise ValueError("Invalid expiration")
        except (ValueError, TypeError, InvalidSignature) as error:
            raise LicenseError("Cette clé d’activation est invalide pour cette édition.") from error
        if expires is not None and time.time() >= expires:
            raise LicenseError("Cette clé d’activation a expiré.")
        return claims

    def status(self) -> dict:
        try:
            public = product_key(self.public_path)
        except FileNotFoundError:
            return {"required": False, "active": True}
        except (LicenseError, OSError) as error:
            return {"required": True, "active": False, "error": str(error)}
        try:
            with self._installed_path(public).open(encoding="ascii") as source:
                claims = self._verify(public, source.read(MAX_CODE + 1).strip())
            return {"required": True, "active": True, "expires": claims["expires"]}
        except FileNotFoundError:
            message = REQUIRED
        except LicenseError as error:
            message = str(error)
        except (UnicodeError, OSError):
            message = "La clé enregistrée ne peut pas être lue."
        return {"required": True, "active": False, "error": message}

    def require(self) -> None:
        if not self.status()["active"]:
            raise LicenseError(REQUIRED)

    def activate(self, code: str) -> None:
        try:
            public = product_key(self.public_path)
        except FileNotFoundError as error:
            raise LicenseError("Cette édition ne demande pas de clé.") from error
        if not isinstance(code, str):
            raise LicenseError("Collez votre clé d’activation.")
        code = code.strip()
        self._verify(public, code)
        self.state_root.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".license-", dir=self.state_root)
        try:
            with os.fdopen(fd, "w", encoding="ascii") as target:
                target.write(code)
            os.replace(temporary, self._installed_path(public))
        finally:
            Path(temporary).unlink(missing_ok=True)
