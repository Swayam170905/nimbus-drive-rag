from dataclasses import dataclass
from typing import Protocol

PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
GDOC = "application/vnd.google-apps.document"
FOLDER = "application/vnd.google-apps.folder"
TEXT = "text/plain"
SUPPORTED = frozenset({PDF, DOCX, GDOC, TEXT})


class ConnectorError(RuntimeError):
    """A sync could not safely finish and must be retried."""


class SkipFile(ValueError):
    """A known file-specific limitation that does not invalidate the listing."""


@dataclass(frozen=True, slots=True)
class Document:
    id: str
    name: str
    path: str
    mime: str
    revision: str
    source: str
    link: str | None = None
    size: int | None = None
    can_download: bool = True

    @property
    def parser_mime(self):
        return DOCX if self.mime == GDOC else self.mime


@dataclass(slots=True)
class Listing:
    files: list[Document]
    excluded_folders: int = 0


class Connector(Protocol):
    identity: str

    def list(self) -> Listing: ...
    def read(self, file: Document, limit: int) -> bytes: ...
