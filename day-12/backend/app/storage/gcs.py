"""The only code that talks to Google Cloud Storage. It stores and signs objects and knows nothing
about users or HTTP."""

import os
from datetime import timedelta
from urllib.parse import quote

import google.auth
import requests
from google.api_core.exceptions import GoogleAPIError, PreconditionFailed
from google.auth.credentials import AnonymousCredentials
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request
from google.cloud import storage
from google.oauth2 import service_account

from app.core.exceptions import ObjectExists, StorageUnavailable

TIMEOUT = 10  # seconds per call, so a stuck storage service can't hold a request forever
ERRORS = (GoogleAPIError, GoogleAuthError, requests.RequestException)


def content_disposition(filename: str) -> str:
    """Download as a file named `filename` instead of showing it in the browser (RFC 6266)."""
    ascii_name = filename.encode("ascii", "ignore").decode() or "file"
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"


class FileStorage:
    def __init__(self, bucket: str, public_url: str | None = None) -> None:
        # Application Default Credentials: the key file named by GOOGLE_APPLICATION_CREDENTIALS,
        # or, on Cloud Run, the service's own account. They also sign the download URLs.
        self.credentials, project = google.auth.default()
        if os.environ.get("STORAGE_EMULATOR_HOST"):
            # The local emulator accepts any request; only signing needs the key.
            client = storage.Client(credentials=AnonymousCredentials(), project="local")
        else:
            client = storage.Client(credentials=self.credentials, project=project)
        self.bucket = client.bucket(bucket)
        self.public_url = public_url  # None: the client's own endpoint (storage.googleapis.com)

    def upload(self, name: str, data: bytes, content_type: str) -> None:
        try:
            blob = self.bucket.blob(name)
            # if_generation_match=0: create only. An object that already exists is never replaced.
            blob.upload_from_string(
                data, content_type=content_type, timeout=TIMEOUT, if_generation_match=0
            )
        except PreconditionFailed as error:
            raise ObjectExists() from error
        except ERRORS as error:
            raise StorageUnavailable() from error

    def signed_url(self, name: str, filename: str, expires: timedelta) -> str:
        """A V4 signed GET URL. Whoever has it can download the object until it expires."""
        try:
            if isinstance(self.credentials, service_account.Credentials):
                signer = {"credentials": self.credentials}  # signed locally with the private key
            else:
                # No private key (Cloud Run): Google signs it through the IAM signBlob API.
                self.credentials.refresh(Request())
                signer = {
                    "service_account_email": self.credentials.service_account_email,
                    "access_token": self.credentials.token,
                }
            return self.bucket.blob(name).generate_signed_url(
                version="v4",
                expiration=expires,
                method="GET",
                response_disposition=content_disposition(filename),
                api_access_endpoint=self.public_url,
                **signer,
            )
        except ERRORS as error:
            raise StorageUnavailable() from error
