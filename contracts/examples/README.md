# Contract examples

One hand-written example per shape in `contracts/models.py`. They are:

- the reference everyone codes against at H0 (WP4 builds the UI on `evaluate_response.json` before the engine exists),
- checked by `tests/test_contracts.py`, so they can't drift from the models.

The response example is the GSK case (55, healthy, Zürich pharmacy, asks for flu and shingles).
Influenza is a plausible mock until WP1 writes `engine/rules/influenza.yaml`; its quote is a placeholder.
