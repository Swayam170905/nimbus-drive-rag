from threading import Lock

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from nimbus.config import ROOT, Settings
from nimbus.connectors.base import ConnectorError
from nimbus.connectors.gdrive import connect
from nimbus.connectors.local import LocalFolder
from nimbus.embedding.ollama import ModelError, Ollama
from nimbus.search.service import ask, sync
from nimbus.search.store import Store


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    query: str = Field(min_length=2, max_length=600)
    folder: str | None = Field(default=None, max_length=200)
    file_name: str | None = Field(default=None, max_length=200)


def create_app(settings=None, model=None, connector_factory=None):
    settings = settings or Settings.from_env()
    model = model or Ollama(settings)
    store = Store(settings.db)
    lock = Lock()
    app = FastAPI(title="Nimbus Drive RAG", version="1.0.0")

    def connector():
        if connector_factory:
            return connector_factory()
        if settings.source == "gdrive":
            return connect(settings.drive_folder, settings.excluded_folders, settings.drive_token)
        return LocalFolder(settings.local_root, settings.excluded_folders)

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(ROOT / "nimbus/static/index.html")

    @app.get("/health")
    def health():
        return {"status": "ok", "source": settings.source}

    @app.post("/sync-drive")
    def sync_drive():
        if not lock.acquire(blocking=False):
            raise HTTPException(409, "A sync is already running.")
        try:
            source = connector()
            try:
                return sync(source, store, model, settings)
            finally:
                if hasattr(source, "close"):
                    source.close()
        except (ConnectorError, ModelError) as exc:
            raise HTTPException(503, str(exc)) from exc
        finally:
            lock.release()

    @app.post("/ask")
    def ask_question(body: Question):
        try:
            return ask(store, model, settings, body.query, body.folder, body.file_name)
        except ModelError as exc:
            raise HTTPException(503, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    return app
