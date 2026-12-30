from dataclasses import dataclass
from os import getenv
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True, slots=True)
class Settings:
    source: str = "local"
    local_root: Path = ROOT / "sample_data" / "drive_upload"
    db: Path = ROOT / "data" / "local.sqlite3"
    drive_folder: str = ""
    drive_token: str = ""
    excluded_folders: frozenset[str] = frozenset({"archive", "restricted"})
    model_url: str = "http://127.0.0.1:11434"
    embed_model: str = "nomic-embed-text"
    chat_model: str = "llama3.2:3b"
    minimum_similarity: float = 0.64
    max_bytes: int = 15 * 1024 * 1024

    @classmethod
    def from_env(cls):
        load_dotenv(ROOT / ".env")
        source = getenv("NIMBUS_SOURCE", "local")
        if source not in {"local", "gdrive"}:
            raise ValueError("NIMBUS_SOURCE must be local or gdrive")
        excluded = getenv("NIMBUS_EXCLUDE_FOLDERS", "Archive,Restricted")
        return cls(
            source=source,
            local_root=Path(getenv("NIMBUS_LOCAL_ROOT", ROOT / "sample_data/drive_upload")),
            db=Path(getenv("NIMBUS_DB", ROOT / "data" / f"{source}.sqlite3")),
            drive_folder=getenv("NIMBUS_DRIVE_FOLDER_ID", "").strip(),
            drive_token=getenv("NIMBUS_DRIVE_TOKEN", "").strip(),
            excluded_folders=frozenset(x.strip().casefold() for x in excluded.split(",") if x.strip()),
            model_url=getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/"),
            embed_model=getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text"),
            chat_model=getenv("OLLAMA_CHAT_MODEL", "llama3.2:3b"),
            minimum_similarity=float(getenv("NIMBUS_MIN_SIMILARITY", "0.64")),
        )
