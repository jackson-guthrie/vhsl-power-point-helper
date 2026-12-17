PY ?= python3
PORT ?= 8000

# The active slice. Override on the command line to rate another sport or season, e.g.
#   make rate SEASON=2024-25 SPORT=baseball INBOX=data/inbox ALIGNMENT=data/alignment/2024-25.json
SEASON ?= 2026-27
SPORT ?= football
REGION ?= 6B
ALIGNMENT ?= $(wildcard data/alignment/$(SEASON)*.json) data/schools/$(SEASON).json
RULES ?= data/rules/$(SEASON)/$(SPORT)/$(REGION).json
INBOX ?= data/inbox/$(SPORT)
GAMES ?= data/games/$(SEASON)/$(SPORT).ndjson
RATINGS ?= data/ratings/$(SEASON)/$(SPORT)/$(REGION).json

.PHONY: all crawl fetch merge ingest rate site serve test clean publish publish-dry demo football teams check check-live check-cloud

# Every sport with an inbox is built; SPORT still overrides for a single one.
SPORTS ?= $(shell ls -d data/inbox/*/ 2>/dev/null | xargs -n1 basename)

all:
	@for sport in $(SPORTS); do \
		$(MAKE) --no-print-directory merge ingest rate SPORT=$$sport || exit 1; \
	done
	$(PY) tools/build_index.py --source data/ratings --dest site/data

# Resolve each school to its Arbiter ids. Runs once a season, not nightly.
teams:
	$(PY) tools/resolve_teams.py --season $(SEASON)

# Nightly pull. A source being down is not a build failure: the cached raw files stay in
# place and make all rebuilds from them, so an outage freezes coverage instead of the site.
crawl:
	-$(PY) -m ingest.adapters.arbiterlive --season $(SEASON) --sport football
	-$(PY) -m ingest.adapters.arbiterlive --season $(SEASON) --sport boys-basketball
	-$(PY) -m ingest.adapters.arbiterlive --season $(SEASON) --sport girls-basketball
	-$(PY) -m ingest.adapters.novasportslive --season $(SEASON) --limit 75

# Reads novasportslive.com, which permits crawling (see ingest/sources.json).
fetch:
	$(PY) -m ingest.adapters.novasportslive --season $(SEASON) --limit 75
	$(PY) -m ingest.adapters.arbiterlive --season $(SEASON)
	$(MAKE) merge

# Picks one row per game across every source in raw/, recording disagreements.
merge:
	$(PY) -m ingest.reconcile --inbox $(INBOX) --precedence arbiterlive novasportslive

ingest:
	$(PY) -m ingest.load --alignment $(ALIGNMENT) --rules $(RULES) \
		--inbox $(INBOX) --out $(GAMES)

# One ratings file per region. Every rule file under the season is a region we publish.
REGIONS ?= $(notdir $(basename $(wildcard data/rules/$(SEASON)/$(SPORT)/*.json)))

rate:
	@for region in $(REGIONS); do \
		$(PY) -m rating.build --alignment $(ALIGNMENT) \
			--rules data/rules/$(SEASON)/$(SPORT)/$$region.json \
			--games $(GAMES) --out data/ratings/$(SEASON)/$(SPORT)/$$region.json || exit 1; \
	done

football: ingest rate site

# Cloudflare Pages serves site/ as its own root, so the built JSON is staged here rather
# than committed twice. site/data/ is generated and gitignored.
site: rate
	$(PY) tools/build_index.py --source data/ratings --dest site/data

# Full build first, so a fresh clone can serve without running anything else.
serve: all
	@echo "http://localhost:$(PORT)"
	$(PY) -m http.server $(PORT) --directory site

# Data is published to Supabase; the files below are the local build.
publish: site
	$(PY) publish_supabase.py

publish-dry: site
	$(PY) publish_supabase.py --dry-run

check:
	$(PY) tools/check_snapshot.py --expect data/expectations/2026-10-23-football-6B.json

check-live:
	python3 tools/check_live.py

check-cloud:
	$(PY) tools/check_supabase.py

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
		--games demo/games.ndjson --out data/ratings/2024-25/baseball/6B.json --demo
	$(PY) tools/build_index.py --source data/ratings --dest site/data
	@echo "demo loaded into the baseball slice - run 'make serve' and pick it in the menu"

clean:
	rm -rf site/data data/games data/ratings
