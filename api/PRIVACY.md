# Privacy and data handling (WP2)

This describes what the API does with patient data. It is written so that it can
back a CyberSeal-style review. Every point refers to code or a test.

## What happens to patient data

| Data | Where it goes | How long |
|---|---|---|
| Patient facts (age, yes/no answers, history) | Body of `POST /api/evaluate`, held in memory | Until the response is sent |
| Booklet photos | `POST /api/read-booklet`, held in memory as bytes. With `READER=local` they go only to the Ollama server at `OLLAMA_URL` (default `localhost`), never to an outside service | Deleted in a `finally` block when the request ends (`api/main.py`) |
| Personal-data page of the booklet | Read by the reader; only birth date and sex are returned (`reader/booklet_map.py: to_person`). Name, address, allergies and the address canton are dropped | Response body only |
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
- **Scrubbed before anything could be sent** (`assistant/scrub.py`): session values by
  exact match, then patterns (dates, AHV, phone, e-mail, long numbers, addresses, titled names, lots,
  exact ages → age bands). No patient context is added: the outgoing text is the scrubbed question only.
- **Layer 2 (local detection model, `ASSISTANT_DETECTOR=gliner`)** catches personal data the session doesn't
  know (other people's names, streets, towns, employers). It runs on the machine that runs the API, loaded from
  the local cache only; no text goes to the model's publisher. For "never leaves the pharmacy" the API must run
  on the pharmacy's machine or network; in a central Swiss deployment it runs there instead.
- **Layer 3 (local rewrite, optional)** may only use a model on localhost; its output is scrubbed again.
- **Fail closed:** if a configured layer is not running, the preview says so and Send is blocked.
- **Preview, then Send.** `/api/assistant/prepare` returns the exact outgoing text; `/api/assistant/ask` accepts only
  that text unchanged (HMAC token), so nothing unscrubbed can be sent through it.
- **Answers are verbatim passages** from the public documents. Optionally (`ASSISTANT_LLM=openrouter`, off by
  default) a model adds a short summary of them; see below.
- Questions and answers are not logged or stored.

### Summary model (`assistant/llm.py`, OpenRouter)

- **What is sent:** the scrubbed question line exactly as shown in the preview ("Question: …") and passages
  from the public documents (D01–D05), plus a fixed system prompt. The model may ask for up to two more searches
  (3 calls at most); those run locally and only the passages they find are sent, with the model's own
  search request echoed back to it. `tests/test_llm.py` asserts the exact
  request body. **What is not sent:** patient facts, booklet history, session values (names, birth date, lots),
  age band, canton, dose counts. The coarse context line was removed from the outgoing text for this reason.
- **Zero data retention on every request:** each body carries `provider: {"zdr": true, "data_collection": "deny"}`,
  so OpenRouter only routes to endpoints that keep no prompts or completions and don't use them for training. The
  provider is pinned to Mistral's own API (`only: ["mistral"]`, no fallbacks); tested for every request.
- **Region:** the default endpoint `openrouter.ai` may route to providers outside Europe. Production sets
  `OPENROUTER_BASE_URL=https://eu.openrouter.ai/api/v1`, which keeps routing in-region (EU/EEA, UK, Switzerland) and
  needs OpenRouter's Business plan; it is the only change needed. Any host other than `openrouter.ai` or
  `eu.openrouter.ai` is refused before a request is made.
- **No logs on our side:** the code that calls the model logs and prints nothing (tested). The API key comes from
  the environment (`.env.example` lists the variables; `.env` is gitignored) and is never written anywhere.
- **Fails safe:** timeout (8 s per call, 18 s for all rounds), network or HTTP error → "summary unavailable", the passages are still shown.
  A summary that cites no passage, cites one that wasn't sent, or reads like a verdict is dropped.
- The data-processing notice must name OpenRouter and the pinned provider while the summary is switched on.

## Hosting plan (Switzerland)

- Run the API in a Swiss data centre (for example Swiss-region infrastructure or
  a hosting provider that keeps data in Switzerland). It needs no database, so it
  can run as one stateless container.
- Terminate TLS at the edge. The API and the UI are served by one process (same origin),
  so CORS is off; `CORS_ORIGINS` allows a separately hosted UI (`api/main.py`).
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
