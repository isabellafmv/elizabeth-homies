"""Download the assistant's local models once, so they run without the network.

Usage: pip install -e '.[pii]' && python scripts/fetch_models.py
Then start the API with ASSISTANT_DETECTOR=gliner. At run time the model is read
from the local Hugging Face cache only (local_files_only): questions never leave.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from assistant.detect import GLINER_MODEL  # noqa: E402


def main() -> None:
    from gliner import GLiNER
    GLiNER.from_pretrained(GLINER_MODEL)  # downloads model + tokenizer into the HF cache
    print(f"{GLINER_MODEL} is cached. Start the API with ASSISTANT_DETECTOR=gliner.")


if __name__ == "__main__":
    main()
