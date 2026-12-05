# Privacy and data handling (WP2)

This describes what the API does with patient data. It is written so that it can
back a CyberSeal-style review. Every point refers to code or a test.

## What happens to patient data

| Data | Where it goes | How long |
|---|---|---|
| Patient facts (age, yes/no answers, history) | Body of `POST /api/evaluate`, held in memory | Until the response is sent |
| Booklet photos | `POST /api/read-booklet`, held in memory as bytes | Deleted in a `finally` block when the request ends (`api/main.py`) |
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

## Counter assistant (`/api/assistant/*`)

- **Rule questions never leave.** "May I vaccinate", "when is dose 2", "flu and shingles today",
  "is it covered for her" are routed to the result card (`assistant/route.py`).
- **Scrubbed and coarsened before anything could be sent** (`assistant/scrub.py`): session values by
  exact match, then patterns (dates, AHV, phone, e-mail, long numbers, addresses, titled names, lots,
  exact ages → age bands). The context is written by the app: age band, canton, dose counts, "about N months ago".
- **Layer 2 (local detection model, `ASSISTANT_DETECTOR=gliner`)** catches personal data the session doesn't
  know (other people's names, streets, towns, employers). It runs on the machine that runs the API, loaded from
  the local cache only; no text goes to the model's publisher. For "never leaves the pharmacy" the API must run
  on the pharmacy's machine or network; in a central Swiss deployment it runs there instead.
- **Layer 3 (local rewrite, optional)** may only use a model on localhost; its output is scrubbed again.
- **Fail closed:** if a configured layer is not running, the preview says so and Send is blocked.
- **Preview, then Send.** `/api/assistant/prepare` returns the exact outgoing text; `/api/assistant/ask` accepts only
  that text unchanged (HMAC token), so nothing unscrubbed can be sent through it.
- **No model today.** Answers are verbatim passages from the public documents. If a model is added, it must be
  zero-retention and hosted in CH/EU, and it receives only the outgoing text shown in the preview.
- Questions and answers are not logged or stored.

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
