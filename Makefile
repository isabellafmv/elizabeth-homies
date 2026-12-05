# Shortcuts. Every target is one plain command, so nothing here is required.
PY   ?= python
PACK ?= data/raw/GSK_Data_Pack

.PHONY: data fixtures types test check

data:      ## regenerate sources.json, cantons.json, GSK Data/markdown and the mock fixtures
	$(PY) scripts/make_data.py "$(PACK)"

fixtures:  ## re-record the engine's demo answers for mock mode (after a rule change)
	$(PY) scripts/dump_demo_fixtures.py

types:     ## regenerate web/src/api/openapi.ts from the API schema (after a contract change)
	cd web && npm run gen:types

test:
	$(PY) -m pytest -q

check: test  ## everything the definition of done asks for
	cd web && npm run build && npm run lint && npm run check:i18n
