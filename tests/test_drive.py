import io
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from nimbus.config import ROOT, Settings
from nimbus.connectors.base import FOLDER, GDOC, PDF, ConnectorError
from nimbus.connectors.gdrive import API, DriveFolder
from nimbus.search.service import sync
from nimbus.search.store import Store


class Response:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status_code = status

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def json(self):
        return self.payload

    def iter_content(self, size):
        while data := self.payload.read(size):
            yield data


class DriveFixture:
    def __init__(self):
        self.updated = False
        self.fail = False
        self.downloads = []

    def get(self, url, *, params, **_):
        if url == API:
            if self.fail:
                return Response({"incompleteSearch": True})
            if "root" in params["q"]:
                if "pageToken" not in params:
                    return Response({"files": [{"id": "pol", "name": "Policies", "mimeType": FOLDER}],
                                     "nextPageToken": "next"})
                return Response({"files": [{"id": "r", "name": "Restricted", "mimeType": FOLDER}]})
            if "pol" not in params["q"]:
                raise AssertionError("Restricted folder was traversed")
            refund = {"id": "refund", "name": "Refund Updated.pdf" if self.updated else "Refund.pdf",
                      "mimeType": PDF, "md5Checksum": "v1"}
            docs = {"id": "docs", "name": "Compliance", "mimeType": GDOC, "version": "1"}
            return Response({"files": [refund] if self.updated else [refund, docs]})
        self.downloads.append(url)
        if url.endswith("/export"):
            assert "wordprocessingml.document" in params["mimeType"]
            file = ROOT / "sample_data/drive_upload/Policies/Compliance_Policy.docx"
        else:
            assert params["alt"] == "media"
            file = ROOT / "sample_data/drive_upload/Policies/Refund_Policy.pdf"
        return Response(io.BytesIO(file.read_bytes()))


class Vectors:
    def embed(self, texts):
        return np.ones((len(texts), 3), dtype=np.float32)


class DriveTest(unittest.TestCase):
    def test_pagination_export_rename_delete_and_failed_listing(self):
        with TemporaryDirectory() as tmp:
            settings = replace(Settings(), source="gdrive", drive_folder="root", db=Path(tmp) / "index.sqlite3")
            store = Store(settings.db)
            fixture = DriveFixture()
            source = DriveFolder("root", settings.excluded_folders, fixture)
            first = sync(source, store, Vectors(), settings)
            self.assertEqual(first["indexed"], 2)
            self.assertEqual(first["excluded_folders"], 1)
            self.assertEqual(len(fixture.downloads), 2)
            self.assertEqual(store.snapshot()[1]["docs"][0]["source"], "gdrive")
            fixture.updated = True
            second = sync(source, store, Vectors(), settings)
            self.assertEqual((second["renamed"], second["deleted"], second["embedded_chunks"]), (1, 1, 0))
            self.assertEqual(len(fixture.downloads), 2)
            last = store.snapshot()
            self.assertEqual(last[1]["refund"][0]["name"], "Refund Updated.pdf")
            fixture.fail = True
            with self.assertRaises(ConnectorError):
                sync(source, store, Vectors(), settings)
            self.assertEqual(last, store.snapshot())


if __name__ == "__main__":
    unittest.main()
