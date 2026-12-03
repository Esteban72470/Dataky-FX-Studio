"""Generate signing keys and issue optional time-limited DataKy FX licenses."""
from argparse import ArgumentParser
from datetime import date, datetime, time, timedelta, timezone
from getpass import getpass
import json
from pathlib import Path
import sys
from uuid import uuid4

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tool"))
from fx_license import PRODUCT, encode


def main():
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init")
    init.add_argument("directory", type=Path, help="Nouveau dossier privé hors du dépôt")
    issue = commands.add_parser("issue")
    issue.add_argument("private_key", type=Path)
    issue.add_argument("--expires", type=date.fromisoformat, help="Dernier jour de validité (UTC), AAAA-MM-JJ")
    args = parser.parse_args()
    try:
        if args.command == "init":
            directory = args.directory.resolve()
            if directory.is_relative_to(ROOT):
                raise ValueError("Choisissez un dossier hors du dépôt.")
            if directory.exists():
                raise ValueError("Choisissez un nouveau dossier.")
            password = getpass("Mot de passe de la clé privée : ")
            if not password or password != getpass("Confirmez le mot de passe : "):
                raise ValueError("Les mots de passe doivent correspondre et être renseignés.")
            key = Ed25519PrivateKey.generate()
            private = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                        serialization.BestAvailableEncryption(password.encode()))
            directory.mkdir(mode=0o700, parents=True, exist_ok=False)
            (directory / "license-signing.pem").write_bytes(private)
            (directory / "license-public.key").write_bytes(key.public_key().public_bytes(
                serialization.Encoding.Raw, serialization.PublicFormat.Raw))
            print(directory / "license-public.key")
        else:
            expires = None
            if args.expires:
                expires = int(datetime.combine(args.expires + timedelta(days=1), time.min, timezone.utc).timestamp())
                if expires <= datetime.now(timezone.utc).timestamp():
                    raise ValueError("Choisissez une date d’expiration future.")
            key = serialization.load_pem_private_key(args.private_key.read_bytes(), getpass("Mot de passe : ").encode())
            if not isinstance(key, Ed25519PrivateKey):
                raise ValueError("Une clé privée Ed25519 est requise.")
            body = json.dumps({"product": PRODUCT, "id": uuid4().hex, "expires": expires},
                              separators=(",", ":"), sort_keys=True).encode()
            print(f"DKFX1.{encode(body)}.{encode(key.sign(body))}")
    except (ValueError, OSError, TypeError, OverflowError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
