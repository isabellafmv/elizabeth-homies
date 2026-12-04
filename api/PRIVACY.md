# Privacy and data handling (WP2)

This describes what the API does with patient data. It is written so that it can
back a CyberSeal-style review. Every point refers to code or a test.

## What happens to patient data

| Data | Where it goes | How long |
|---|---|---|
| Patient facts (age, yes/no answers, history) | Body of `POST /evaluate`, held in memory | Until the response is sent |
| Booklet photos | `POST /read-booklet`, held in memory as bytes | Deleted in a `finally` block when the request ends (`api/main.py`) |
| Answers | Response body only | Not stored. `Cache-Control: no-store` stops browsers and proxies from caching them |

- **No database and no files.** The API has no state. Nothing is written to disk.
  `tests/test_api.py::test_api_code_has_no_logging_or_file_writes` checks this in
  the API code.
- **No patient data in logs.** The API logs nothing itself. Uvicorn's access log
  records only the method, path and status code, never the request body. To
  turn even that off in production, start the server with `--no-access-log`.
- **No patient data in the audit trail.** `rule_ids` and `rules_version` record
  *which rules* fired, never the facts that triggered them.
- **No patient data in the browser.** The web app keeps the session in memory
  only (no localStorage), and "Clear session" wipes it (WP4).
- **The canton is the pharmacy's**, set in the branch profile. The patient's
  place of residence is never asked for.

## Hosting plan (Switzerland)

- Run the API in a Swiss data centre (for example Swiss-region infrastructure or
  a hosting provider that keeps data in Switzerland). It needs no database, so it
  can run as one stateless container.
- Terminate TLS at the edge, and allow only the pharmacy web app's origin in CORS
  (`api/main.py`; it is `localhost:5173` in development).
- The booklet reader (WP3) is chosen with the `READER` variable (`mock`, `local` or
  `hosted`). Prefer `local`. If a hosted vision model is used, it must be hosted in Switzerland or the EU, must not keep the images, and
  must be named in the pharmacy's data-processing notice.
- Under the revised Swiss data-protection law (revDSG), health data is sensitive
  personal data. Processing it only for the length of the request, with nothing
  kept, keeps the amount of data processed to a minimum by design.

## Data-pack sources

The cantonal table and the official PDFs are built into `data/generated/`. That
folder is gitignored. The data pack must stay internal (case rules), so no public
deployment may serve those files.
