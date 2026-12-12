import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from start_backend import run

from tests.mock_google_cloud import start_mock_google_server


def main() -> None:
    server, base_url, _ = start_mock_google_server()
    os.environ.setdefault("OMNIS_GOOGLE_AUTH_URL", f"{base_url}/o/oauth2/v2/auth")
    os.environ.setdefault("OMNIS_GOOGLE_OAUTH_BASE", base_url)
    os.environ.setdefault("OMNIS_GOOGLE_API_BASE", base_url)
    os.environ.setdefault("OMNIS_GOOGLE_DOCS_BASE", base_url)
    os.environ.setdefault("OMNIS_GOOGLE_SHEETS_BASE", base_url)
    os.environ.setdefault("OMNIS_GOOGLE_FORMS_BASE", base_url)
    os.environ.setdefault("OMNIS_GOOGLE_PEOPLE_BASE", base_url)
    os.environ.setdefault("OMNIS_GOOGLE_MAPS_BASE", base_url)
    os.environ.setdefault("OMNIS_GOOGLE_PLACES_BASE", base_url)
    try:
        run(8001)
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
