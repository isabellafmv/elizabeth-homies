"""Step 1 check: send one booklet page to the local vision model and get JSON back.

Runs in the container; the model runs natively on the Mac (Ollama + Metal GPU).
    python smoke_test.py /data/booklets/B1_Meier_p1-2.jpg --model qwen3-vl:8b
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import time

import httpx

OLLAMA = os.environ.get("OLLAMA_URL", "http://host.docker.internal:11434")

# Minimal extraction format for the smoke test; the full output format is schema.py.
FORMAT = {
    "type": "object",
    "properties": {
        "pages": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "page_number": {"type": ["integer", "null"]},
                    "section_title": {"type": "string"},
                    "patient": {
                        "type": ["object", "null"],
                        "properties": {
                            "last_name": {"type": ["string", "null"]},
                            "first_name": {"type": ["string", "null"]},
                            "date_of_birth": {"type": ["string", "null"]},
                            "sex": {"type": ["string", "null"]},
                            "address": {"type": ["string", "null"]},
                        },
                    },
                    "rows": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "date_as_written": {"type": "string"},
                                "vaccine_as_written": {"type": "string"},
                                "source": {"type": "string", "enum": ["sticker", "handwritten", "both"]},
                                "lot": {"type": ["string", "null"]},
                                "sticker_expiry": {"type": ["string", "null"]},
                                "illegible": {"type": "boolean"},
                            },
                            "required": ["date_as_written", "vaccine_as_written", "source", "illegible"],
                        },
                    },
                },
                "required": ["section_title", "rows"],
            },
        }
    },
    "required": ["pages"],
}

PROMPT = """This photo shows an open Swiss vaccination booklet (two pages, German or French).
Transcribe it exactly. For each page: the printed section title, the personal data if the
page has it, and every filled table row from top to bottom.
- date_as_written: the date in the Datum/Date column exactly as written (do not reformat).
- vaccine_as_written: the vaccine name from the sticker or the handwriting, exactly as written.
- sticker_expiry: the "EXP:" value on the sticker. It is NOT the vaccination date.
- If any character is unclear, write "?" for it and set illegible=true. Never guess.
Skip empty rows. Ignore stamps and signatures."""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--model", default=os.environ.get("VLM_MODEL", "qwen3-vl:8b-instruct"))
    a = ap.parse_args()

    img = base64.b64encode(open(a.image, "rb").read()).decode()
    t = time.time()
    r = httpx.post(f"{OLLAMA}/api/chat", timeout=600, json={
        "model": a.model,
        "stream": False,
        "think": False,          # Qwen3-VL otherwise reasons first and can leave content empty
        "format": FORMAT,
        "options": {"temperature": 0},
        "messages": [{"role": "user", "content": PROMPT, "images": [img]}],
    })
    r.raise_for_status()
    body = r.json()
    content = body["message"].get("content", "")
    if not content.strip():
        raise SystemExit(f"Empty answer from model. Raw reply: {json.dumps(body)[:2000]}")
    print(json.dumps(json.loads(content), indent=2, ensure_ascii=False))
    print(f"\n{a.model}: {time.time() - t:.1f}s")


if __name__ == "__main__":
    main()
