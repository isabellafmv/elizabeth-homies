"""Write the API's OpenAPI schema to a file (default: stdout), without starting a server.

Used by `npm run gen:types` (web/package.json) to regenerate web/src/api/openapi.ts.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api.main import app  # noqa: E402

if __name__ == "__main__":
    schema = json.dumps(app.openapi(), indent=2, ensure_ascii=False)
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(schema + "\n")
    else:
        print(schema)
