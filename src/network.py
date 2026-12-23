"""Additional trusted CAs for networks with HTTPS inspection."""

import os
import ssl
import threading
from pathlib import Path

import certifi
from filelock import FileLock

_TRUST_LOCK = threading.Lock()


def configure_network_trust(root: Path) -> None:
    configured = os.getenv("EXTRA_CA_CERTS", "").strip()
    extra = Path(configured).expanduser() if configured else root / "credentials/network-ca.pem"
    if not extra.is_absolute():
        extra = root / extra
    if not extra.is_file():
        if configured:
            raise ValueError("Arquivo EXTRA_CA_CERTS não encontrado.")
        return
    # Validate the PEM before changing any process configuration. No TLS bypass is used.
    content = Path(certifi.where()).read_bytes().rstrip() + b"\n" + extra.read_bytes()
    ssl.create_default_context(cafile=str(extra))
    bundle = root / ".cache/tls/ca-bundle.pem"
    bundle.parent.mkdir(parents=True, exist_ok=True)
    with _TRUST_LOCK, FileLock(str(bundle) + ".lock", timeout=30):
        if not bundle.exists() or bundle.read_bytes() != content:
            temporary = bundle.with_suffix(".tmp")
            temporary.write_bytes(content)
            temporary.replace(bundle)
        for name in ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE"):
            os.environ[name] = str(bundle)
