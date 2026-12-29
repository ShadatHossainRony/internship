"""FileStorage: which client it builds, what it sends to Cloud Storage, how it signs. No network."""

from datetime import timedelta
from unittest.mock import Mock, create_autospec
from urllib.parse import parse_qs, urlsplit

import pytest
import requests
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from google.api_core.exceptions import PreconditionFailed, ServiceUnavailable
from google.auth.credentials import AnonymousCredentials
from google.auth.exceptions import RefreshError
from google.oauth2 import service_account

from app.core.exceptions import ObjectExists, StorageUnavailable
from app.storage import gcs
from app.storage.gcs import FileStorage, content_disposition

FIFTEEN_MINUTES = timedelta(minutes=15)


@pytest.fixture
def client_class(monkeypatch):
    """Replaces storage.Client; client_class.return_value is the client the code gets."""
    mock = Mock()
    monkeypatch.setattr(gcs.storage, "Client", mock)
    return mock


def use_credentials(monkeypatch, credentials):
    monkeypatch.setattr(gcs.google.auth, "default", lambda: (credentials, "my-project"))


def blob(client_class):
    return client_class.return_value.bucket.return_value.blob.return_value


def test_uses_the_default_credentials_and_project(monkeypatch, client_class):
    monkeypatch.delenv("STORAGE_EMULATOR_HOST", raising=False)
    credentials = Mock()
    use_credentials(monkeypatch, credentials)
    FileStorage("user-files")
    client_class.assert_called_once_with(credentials=credentials, project="my-project")
    client_class.return_value.bucket.assert_called_once_with("user-files")


def test_the_emulator_gets_anonymous_requests(monkeypatch, client_class):
    monkeypatch.setenv("STORAGE_EMULATOR_HOST", "http://gcs:4443")
    use_credentials(monkeypatch, Mock())
    FileStorage("user-files")
    kwargs = client_class.call_args.kwargs
    assert isinstance(kwargs["credentials"], AnonymousCredentials)
    assert kwargs["project"] == "local"


def test_upload_sends_the_bytes_and_type_with_a_timeout(monkeypatch, client_class):
    use_credentials(monkeypatch, Mock())
    FileStorage("user-files").upload("users/1/2", b"hello", "text/plain")
    client_class.return_value.bucket.return_value.blob.assert_called_once_with("users/1/2")
    blob(client_class).upload_from_string.assert_called_once_with(
        b"hello", content_type="text/plain", timeout=10, if_generation_match=0
    )


def test_an_existing_object_is_never_replaced(monkeypatch, client_class):
    use_credentials(monkeypatch, Mock())
    blob(client_class).upload_from_string.side_effect = PreconditionFailed("exists")
    with pytest.raises(ObjectExists):
        FileStorage("user-files").upload("users/1/2", b"hello", "text/plain")


@pytest.mark.parametrize("error", [ServiceUnavailable("down"), requests.ConnectionError("refused")])
def test_storage_errors_become_storage_unavailable(monkeypatch, client_class, error):
    use_credentials(monkeypatch, Mock())
    blob(client_class).upload_from_string.side_effect = error
    with pytest.raises(StorageUnavailable):
        FileStorage("user-files").upload("users/1/2", b"hello", "text/plain")


def test_a_key_file_signs_locally(monkeypatch, client_class):
    credentials = create_autospec(service_account.Credentials, instance=True)
    use_credentials(monkeypatch, credentials)
    blob(client_class).generate_signed_url.return_value = "https://signed"

    storage = FileStorage("user-files", public_url="http://localhost:4443")
    assert storage.signed_url("users/1/2", "notes.txt", FIFTEEN_MINUTES) == "https://signed"
    blob(client_class).generate_signed_url.assert_called_once_with(
        version="v4",
        expiration=FIFTEEN_MINUTES,
        method="GET",
        response_disposition=content_disposition("notes.txt"),
        api_access_endpoint="http://localhost:4443",
        credentials=credentials,
    )
    credentials.refresh.assert_not_called()


def test_without_a_key_google_signs_through_iam(monkeypatch, client_class):
    """Cloud Run: the credentials have an account email and a token, but no private key."""
    credentials = Mock(service_account_email="api@project.iam.gserviceaccount.com", token="tok")
    use_credentials(monkeypatch, credentials)

    FileStorage("user-files").signed_url("users/1/2", "notes.txt", FIFTEEN_MINUTES)
    credentials.refresh.assert_called_once()
    kwargs = blob(client_class).generate_signed_url.call_args.kwargs
    assert kwargs["service_account_email"] == "api@project.iam.gserviceaccount.com"
    assert kwargs["access_token"] == "tok"
    assert kwargs["api_access_endpoint"] is None  # the client's own: storage.googleapis.com


def test_a_failed_token_refresh_becomes_storage_unavailable(monkeypatch, client_class):
    credentials = Mock()
    credentials.refresh.side_effect = RefreshError("metadata server unreachable")
    use_credentials(monkeypatch, credentials)
    with pytest.raises(StorageUnavailable):
        FileStorage("user-files").signed_url("users/1/2", "notes.txt", FIFTEEN_MINUTES)


def test_a_real_signature_for_the_emulator(monkeypatch):
    """The real client and a throwaway key: the URL points to the emulator and carries a V4
    signature, the expiry and the download name. Signing needs no network."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    credentials = service_account.Credentials.from_service_account_info(
        {
            "client_email": "signer@local.iam.gserviceaccount.com",
            "private_key": pem,
            "token_uri": "https://oauth2.googleapis.com/token",
        }
    )
    monkeypatch.setenv("STORAGE_EMULATOR_HOST", "http://gcs:4443")
    use_credentials(monkeypatch, credentials)

    url = FileStorage("user-files", public_url="http://localhost:4443").signed_url(
        "users/1/2", "notes.txt", FIFTEEN_MINUTES
    )
    parts = urlsplit(url)
    query = parse_qs(parts.query)
    assert (
        f"{parts.scheme}://{parts.netloc}{parts.path}"
        == "http://localhost:4443/user-files/users/1/2"
    )
    assert query["X-Goog-Algorithm"] == ["GOOG4-RSA-SHA256"]
    assert query["X-Goog-Expires"] == ["900"]
    assert query["response-content-disposition"] == [content_disposition("notes.txt")]
    assert len(query["X-Goog-Signature"][0]) == 512  # RSA-2048, hex


@pytest.mark.parametrize(
    "filename, header",
    [
        ("notes.txt", "attachment; filename=\"notes.txt\"; filename*=UTF-8''notes.txt"),
        ("résumé.pdf", "attachment; filename=\"rsum.pdf\"; filename*=UTF-8''r%C3%A9sum%C3%A9.pdf"),
        ("日本", "attachment; filename=\"file\"; filename*=UTF-8''%E6%97%A5%E6%9C%AC"),
    ],
)
def test_content_disposition(filename, header):
    assert content_disposition(filename) == header
