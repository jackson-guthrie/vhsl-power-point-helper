PY ?= python3

.PHONY: all ingest rate site serve test clean publish publish-dry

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

clean:
	rm -rf site/data data/games
