# Shortcuts. Every target is one plain command, so nothing here is required.
PY   ?= python
PACK ?= data/raw/GSK_Data_Pack

.PHONY: data update promote rollback fetch fixtures types test check

data:      ## regenerate sources.json, cantons.json, GSK Data/markdown and the mock fixtures
	$(PY) scripts/make_data.py "$(PACK)"

# New data: build into data/staging + REPORT.md, review, then promote. Pass options in ARGS:
#   make update ARGS='--pdf D03=~/new.pdf --version D03="Amendment of 01.03.2027"'
update:    ## stage new data (data/staging), write REPORT.md; exit 1 = review needed
	$(PY) scripts/update_data.py $(ARGS)

promote:   ## tests + review gate against staging, then make it live (keeps data/previous)
	$(PY) scripts/update_data.py --promote

rollback:  ## restore data/previous
	$(PY) scripts/update_data.py --rollback

fetch:     ## download the public documents and report which changed (no upload, no T01)
	$(PY) scripts/fetch_sources.py

fixtures:  ## re-record the engine's demo answers for mock mode (after a rule change)
	$(PY) scripts/dump_demo_fixtures.py

types:     ## regenerate web/src/api/openapi.ts from the API schema (after a contract change)
	cd web && npm run gen:types

test:
	$(PY) -m pytest -q

check: test  ## everything the definition of done asks for
	cd web && npm run build && npm run lint && npm run check:i18n
