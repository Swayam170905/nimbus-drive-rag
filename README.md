# Nimbus Drive RAG

A local knowledge base for Assignment 2. Sync a folder of company documents, ask a question, and get a concise answer with file and page citations. The supplied Nimbus files are fictional test fixtures.

## Run the sample

Use Python 3.13 and Ollama. From the repository root:

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
ollama pull nomic-embed-text
ollama pull llama3.2:3b
```

Start Ollama in its app or with `ollama serve`, then start the API:

```sh
python -m uvicorn nimbus.api.main:create_app --factory --host 127.0.0.1 --port 8001
```

Open [the Nimbus UI](http://127.0.0.1:8001/), click **Sync documents**, then ask a question. The default source is the bundled local snapshot. [Swagger UI](http://127.0.0.1:8001/docs) documents the API. The app is intended for a trusted local operator and has no user accounts.

## Connect Google Drive

Use a dedicated folder for the sample. Upload the contents of `sample_data/drive_upload` and keep the subfolders. To exercise native Docs export, convert the two Word policies to Google Docs and move those Word copies out of the test folder.

1. In a Google Cloud project, enable the Google Drive API.
2. Choose one credential method.
   - **Service account.** Create a service account in the project. Share the test folder with its email as **Viewer**. Put its credentials in `secrets/service-account.json`, or use an existing scoped Application Default Credentials setup. Follow your organization's rules for service account keys.
   - **Desktop OAuth.** Configure the OAuth consent screen and add your Google account as a test user when applicable. Create a **Desktop app** OAuth client and save the downloaded JSON as `secrets/credentials.json`. Run `python -m scripts.authorize_drive secrets/credentials.json` locally and approve read-only Drive access. The script saves `secrets/token.json`.
3. Copy `.env.example` to `.env`. Set `NIMBUS_SOURCE=gdrive` and `NIMBUS_DRIVE_FOLDER_ID` to the ID after `/folders/` in the Drive folder URL. Set `GOOGLE_APPLICATION_CREDENTIALS=secrets/service-account.json` for a service account file, or `NIMBUS_DRIVE_TOKEN=secrets/token.json` for desktop OAuth.
4. Restart the API. Confirm **Source: Google Drive** in the UI, then sync. Ask the refund question and check that its citation has `source: gdrive`.
5. To test incremental changes, follow `sample_data/sync_changes/INSTRUCTIONS.txt` in the test folder. Sync again and check the 10-day refund answer, the new SOP filename, and the refusal after the leave policy is removed.

[Google Drive OAuth setup](https://developers.google.com/workspace/drive/api/quickstart/python) · [Drive export formats](https://developers.google.com/workspace/drive/api/guides/ref-export-formats)

## API and examples

```sh
curl -fsS -X POST http://127.0.0.1:8001/sync-drive
curl -fsS http://127.0.0.1:8001/ask -H 'Content-Type: application/json' \
  -d '{"query":"What is our refund policy?","folder":"Policies"}'
```

`POST /sync-drive` reports indexed, unchanged, renamed, deleted, skipped, and embedded counts. `POST /ask` accepts `query` and optional `folder` or `file_name` filters. It returns `answer`, a list of source file names, and citations with document ID, path, source, page, and evidence excerpt. Drive citations also carry the source link when available. A refusal has empty source and citation lists. An active sync returns 409 to another sync request in the same process. Connector and model outages return 503.

See [sample outputs](sample-outputs.md) for answers captured from a real local run.

## Architecture

```text
Drive folder or local snapshot
  → connector lists and fetches the changed files
  → parser extracts passages with page and table metadata
  → Ollama batches Nomic embeddings
  → SQLite commits text, metadata and normalized vectors
  → FAISS retrieves passages by cosine similarity
  → Llama 3.2 answers with cited passage IDs
```

- **Connectors.** The Drive adapter pages through the folder tree and uses Drive IDs for identity. It exports Google Docs as DOCX to retain tables. PDFs, TXT, and Word files use media downloads. The local adapter supports an offline demo with the same pipeline.
- **Processing.** The parser normalizes Unicode, keeps headers with each extracted table row, and splits chapter prose into windows of up to 125 words with 25 words of overlap within a page. It skips corrupt, locked, oversized, and image-only files. Common instruction lines are dropped from evidence.
- **Sync.** The app compares Drive content checksums or version metadata with stored records. An unchanged document reuses its vectors. A rename with the same checksum updates metadata without embedding again. A complete listing determines deletions. List or model failures leave the last committed snapshot intact. FastAPI runs these synchronous operations in its worker pool and a single-process lock serializes syncs.
- **Retrieval.** FAISS uses exact inner-product search over normalized vectors. A small term-overlap boost helps with names, and an exact table-row label disambiguates grades and employment types. The model receives up to six passages and the server validates its citation IDs. The current index is rebuilt in memory from SQLite on each query, suitable for this sample-sized collection.
- **Visibility.** The connector excludes `Archive` and `Restricted` folders by default. Query-time folder and file filters narrow the indexed corpus. This is one trusted local knowledge base, with no per-user Drive ACL replication or live revocation between syncs.

## Reproduce verification

```sh
python -m unittest discover -s tests -v
python -m scripts.evaluate
```

The first command tests paginated Drive listing, Docs export requests, metadata-only rename, deletion, and safe handling of an incomplete listing using simulated Drive responses. The second command uses the real local Ollama models and a disposable copy of the sample dataset, including the refund revision, SOP rename, leave deletion, and a restart against the same database. The local snapshot identifies files by path, so its rename appears as an add and delete.

The live Google Drive test passed with a read-only service account. See the live results in [sample outputs](sample-outputs.md#live-google-drive-run). A new installation needs its own Drive folder and credentials. OCR, complex merged tables, large-corpus optimization, and general prompt-injection resistance remain outside the verified scope.
