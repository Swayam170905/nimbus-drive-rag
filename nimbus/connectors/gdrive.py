import re
import time
from pathlib import PurePosixPath
from urllib.parse import quote

import google.auth
import requests
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import AuthorizedSession
from google.oauth2.credentials import Credentials

from .base import DOCX, FOLDER, GDOC, ConnectorError, Document, Listing, SkipFile

SCOPE = "https://www.googleapis.com/auth/drive.readonly"
API = "https://www.googleapis.com/drive/v3/files"
ID = re.compile(r"[A-Za-z0-9_-]+")
FIELDS = ("nextPageToken,incompleteSearch,files("
          "id,name,mimeType,version,modifiedTime,md5Checksum,size,webViewLink,capabilities/canDownload)")


def connect(folder_id, excluded, token_file):
    if not ID.fullmatch(folder_id):
        raise ConnectorError("Set NIMBUS_DRIVE_FOLDER_ID to the ID of the Drive folder.")
    try:
        if token_file:
            credentials = Credentials.from_authorized_user_file(token_file, scopes=[SCOPE])
        else:
            credentials, _ = google.auth.default(scopes=[SCOPE])
    except (GoogleAuthError, OSError, ValueError) as exc:
        raise ConnectorError("Configure Google Drive credentials before syncing.") from exc
    return DriveFolder(folder_id, excluded, AuthorizedSession(credentials))


class DriveFolder:
    def __init__(self, folder_id, excluded, session):
        self.folder = folder_id
        self.excluded = excluded
        self.session = session
        self.identity = f"gdrive:{folder_id}"

    def close(self):
        self.session.close()

    def _get(self, url, params, *, stream=False):
        for attempt in range(3):
            try:
                response = self.session.get(url, params=params, timeout=(5, 30),
                                            stream=stream, allow_redirects=False)
            except (requests.RequestException, GoogleAuthError) as exc:
                if attempt == 2:
                    raise ConnectorError("Google Drive was unreachable or authorization expired.") from exc
            else:
                if response.status_code not in {429, 500, 502, 503, 504}:
                    return response
                response.close()
            if attempt < 2:
                time.sleep(0.4 * 2 ** attempt)
        raise ConnectorError("Google Drive is temporarily unavailable. Retry sync.")

    def list(self):
        result = Listing([])
        pending = [(self.folder, PurePosixPath())]
        visited = set()
        while pending:
            folder, path = pending.pop()
            if folder in visited:
                continue
            visited.add(folder)
            if not ID.fullmatch(folder):
                raise ConnectorError("Google Drive returned an invalid folder ID.")
            params = {
                "q": f"'{folder}' in parents and trashed = false",
                "fields": FIELDS, "pageSize": 100,
                "supportsAllDrives": "true", "includeItemsFromAllDrives": "true",
            }
            tokens = set()
            while True:
                with self._get(API, params) as response:
                    if response.status_code != 200:
                        raise ConnectorError(f"Google Drive listing failed (HTTP {response.status_code}).")
                    try:
                        page = response.json()
                    except ValueError as exc:
                        raise ConnectorError("Google Drive returned an invalid listing.") from exc
                if page.get("incompleteSearch"):
                    raise ConnectorError("Google Drive returned an incomplete listing. Nothing was replaced.")
                for item in page.get("files", []):
                    name = item["name"]
                    mime = item["mimeType"]
                    # Slashes in a Drive name are literal characters, not folder separators.
                    child = path / name.replace("/", "∕").replace("\\", "⧵")
                    if mime == FOLDER:
                        if name.casefold() in self.excluded:
                            result.excluded_folders += 1
                        else:
                            pending.append((item["id"], child))
                        continue
                    revision = item.get("md5Checksum") or ":".join(
                        str(item.get(key, "")) for key in ("version", "modifiedTime")
                    )
                    result.files.append(Document(
                        item["id"], name, child.as_posix(), mime, revision, "gdrive",
                        item.get("webViewLink"), int(item["size"]) if "size" in item else None,
                        item.get("capabilities", {}).get("canDownload", True),
                    ))
                token = page.get("nextPageToken")
                if not token:
                    break
                if token in tokens:
                    raise ConnectorError("Google Drive returned a repeated page token.")
                tokens.add(token)
                params["pageToken"] = token
        return result

    def read(self, file, limit):
        url = f"{API}/{quote(file.id, safe='')}"
        if file.mime == GDOC:
            url += "/export"
            params = {"mimeType": DOCX}
        else:
            params = {"alt": "media", "supportsAllDrives": "true"}

        buffer = bytearray()
        try:
            with self._get(url, params, stream=True) as response:
                if response.status_code in {403, 404}:
                    raise SkipFile("not_downloadable")
                if response.status_code != 200:
                    raise ConnectorError(f"Google Drive download failed (HTTP {response.status_code}).")
                for part in response.iter_content(65536):
                    buffer.extend(part)
                    if len(buffer) > limit:
                        raise SkipFile("file_too_large")
        except requests.RequestException as exc:
            raise ConnectorError("A Drive download was interrupted. Retry sync.") from exc
        return bytes(buffer)
