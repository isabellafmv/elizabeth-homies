# Booklet ground truth (WP3)

One YAML per booklet (`B1_Meier.yaml` … `B5_Morand.yaml`), hand-transcribed from
`data/raw/GSK_Data_Pack/03_Vaccination_booklets/`. Each entry is a `HistoryEntry`
(see `contracts/models.py`). Used by the mock reader and to measure the real
adapters' field accuracy. Transcribe what is written; if unreadable, leave the
field `null` and write what you see in `raw_text`.

`B2_Rochat.yaml` is a partial starter with the one entry the golden cases use.
