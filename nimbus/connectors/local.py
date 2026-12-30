from pathlib import Path

from .base import DOCX, PDF, TEXT, ConnectorError, Document, Listing, SkipFile

TYPES = {".pdf": PDF, ".docx": DOCX, ".txt": TEXT}


class LocalFolder:
    def __init__(self, root: Path, excluded: frozenset[str]):
        self.root = root.resolve()
        self.excluded = excluded
        self.identity = f"local:{self.root}"

    def list(self):
        if not self.root.is_dir():
            raise ConnectorError("The local sample folder does not exist.")
        listing = Listing([])
        pending = [self.root]
        try:
            while pending:
                for path in sorted(pending.pop().iterdir()):
                    if path.is_symlink():
                        continue
                    if path.is_dir():
                        if path.name.casefold() in self.excluded:
                            listing.excluded_folders += 1
                        else:
                            pending.append(path)
                    elif path.is_file():
                        info = path.stat()
                        relative = path.relative_to(self.root).as_posix()
                        listing.files.append(Document(
                            id=relative, name=path.name, path=relative,
                            mime=TYPES.get(path.suffix.casefold(), "unsupported"),
                            revision=f"{info.st_mtime_ns}:{info.st_size}",
                            source="local", size=info.st_size,
                        ))
        except OSError as exc:
            raise ConnectorError("The local folder changed or could not be read. Retry sync.") from exc
        return listing

    def read(self, file, limit):
        path = self.root / file.path
        try:
            with path.open("rb") as handle:
                payload = handle.read(limit + 1)
        except OSError as exc:
            raise ConnectorError("A local file changed while syncing. Retry sync.") from exc
        if len(payload) > limit:
            raise SkipFile("file_too_large")
        return payload
