"""Save a local read-only Drive OAuth token from a Desktop OAuth client."""

import argparse
import os
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

from nimbus.connectors.gdrive import SCOPE


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client", type=Path, help="Desktop OAuth client JSON")
    parser.add_argument("--token", type=Path, default=Path("secrets/token.json"))
    args = parser.parse_args()
    if args.token.exists():
        parser.error("Choose a new token path or move the old token first.")
    flow = InstalledAppFlow.from_client_secrets_file(str(args.client), [SCOPE])
    credentials = flow.run_local_server(host="localhost", port=0, timeout_seconds=180)
    if not credentials.has_scopes([SCOPE]):
        raise SystemExit("Read-only Drive access was not granted.")
    args.token.parent.mkdir(exist_ok=True, parents=True)
    descriptor = os.open(args.token, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w") as file:
        file.write(credentials.to_json())
    print(f"Saved Drive token to {args.token}. Keep this file outside version control.")


if __name__ == "__main__":
    main()
