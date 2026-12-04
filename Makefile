PY ?= python3

.PHONY: all ingest rate site serve test clean publish publish-dry demo

all: ingest site

ingest:
	$(PY) -m ingest.load

rate:
	$(PY) -m rating.build

# Pages serves site/ as its own root, so the published JSON is copied in here rather
# than committed twice. site/data/ is generated and gitignored.
site: rate
	mkdir -p site/data
	cp data/ratings/2024-25/baseball/6B.json site/data/ratings.json

serve: site
	$(PY) -m http.server 8000 --directory site

# Data lives on the `data` branch, not in the code tree.
publish: site
	$(PY) publish.py

publish-dry: site
	$(PY) publish.py --dry-run

test:
	$(PY) -m unittest discover -s tests -t . -v

# End-to-end demo with six fictional schools. No real school's data is used, and the
# page labels it as a demo so it can never be mistaken for standings.
demo:
	$(PY) -m ingest.load --alignment demo/alignment.json \
		--rules data/rules/2024-25/baseball/6B.json \
		--inbox demo/inbox --out demo/games.ndjson
	$(PY) -m rating.build --alignment demo/alignment.json \
		--rules data/rules/2024-25/baseball/6B.json \
		--games demo/games.ndjson --out site/data/ratings.json --demo
	@echo "demo written to site/data/ratings.json - run 'make serve' to view it"

clean:
	rm -rf site/data data/games
