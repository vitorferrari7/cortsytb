import os
import ssl
from pathlib import Path
from unittest.mock import MagicMock

import certifi
import pytest

from src.config import Settings
from src.downloader import download_video
from src.network import configure_network_trust


@pytest.fixture
def isolated_tls(monkeypatch):
    keys = ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "EXTRA_CA_CERTS")
    for key in keys:
        monkeypatch.delenv(key, raising=False)
    yield
    for key in keys:
        os.environ.pop(key, None)


def test_additional_ca_is_validated_and_applied(tmp_path, isolated_tls):
    extra = tmp_path / "credentials/network-ca.pem"
    extra.parent.mkdir()
    # A real CA bundle exercises OpenSSL parsing without a network call.
    extra.write_bytes(Path(certifi.where()).read_bytes())
    configure_network_trust(tmp_path)
    bundle = Path(os.environ["SSL_CERT_FILE"])
    assert extra.read_bytes() in bundle.read_bytes()
    assert os.environ["REQUESTS_CA_BUNDLE"] == str(bundle)
    assert ssl.create_default_context().verify_mode == ssl.CERT_REQUIRED


def test_invalid_ca_never_disables_certificate_validation(tmp_path, isolated_tls):
    extra = tmp_path / "credentials/network-ca.pem"
    extra.parent.mkdir()
    extra.write_text("invalid certificate", encoding="ascii")
    with pytest.raises(ssl.SSLError):
        configure_network_trust(tmp_path)
    assert "SSL_CERT_FILE" not in os.environ


def test_missing_explicit_ca_is_actionable(tmp_path, isolated_tls, monkeypatch):
    monkeypatch.setenv("EXTRA_CA_CERTS", "missing.pem")
    with pytest.raises(ValueError, match="EXTRA_CA_CERTS"):
        configure_network_trust(tmp_path)


def test_downloader_uses_trust_store_with_verification_enabled(tmp_path, monkeypatch):
    import yt_dlp

    downloader = MagicMock()
    downloader.__enter__.return_value = downloader
    downloader.extract_info.return_value = {"title": "test", "duration": 60}
    factory = MagicMock(return_value=downloader)
    monkeypatch.setattr(yt_dlp, "YoutubeDL", factory)
    (tmp_path / "source.mp4").write_bytes(b"test")
    download_video("https://youtu.be/test", tmp_path, Settings())
    options = factory.call_args.args[0]
    assert "no-certifi" in options["compat_opts"]
    assert not options.get("nocheckcertificate", False)


@pytest.mark.parametrize(
    "failure,expected",
    [
        ("CERTIFICATE_VERIFY_FAILED", "EXTRA_CA_CERTS"),
        ("HTTP Error 403: Forbidden", "proxy/firewall"),
    ],
)
def test_download_error_keeps_original_network_diagnosis(tmp_path, monkeypatch, failure, expected):
    import yt_dlp

    def factory(options):
        options["logger"].warning(failure)
        raise yt_dlp.utils.DownloadError("Failed to extract any player response")

    monkeypatch.setattr(yt_dlp, "YoutubeDL", factory)
    with pytest.raises(RuntimeError, match=expected):
        download_video("https://youtu.be/test", tmp_path, Settings())
