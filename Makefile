# VoicelyLab: common tasks. Run `make` (or `make help`) to list them.
# Needs uv (https://docs.astral.sh/uv/), which also brings the right Python.
# `make package` makes everything for a release on the system it runs on. On Windows, run make in
# MSYS2's UCRT64 shell (see README.md).

BUNDLE_ID ?= io.github.liotauhid.voicelylab

# uv on PATH, or where its installers put it: an MSYS2 shell does not see Windows' PATH
ifndef UV
UV := $(shell command -v uv 2>/dev/null || for d in "$$HOME/.local/bin" "$$HOME/.cargo/bin" \
	"$$(cygpath -u "$$USERPROFILE" 2>/dev/null)/.local/bin" \
	"$$(cygpath -u "$$LOCALAPPDATA" 2>/dev/null)/Microsoft/WinGet/Links"; do \
	for f in "$$d/uv" "$$d/uv.exe"; do if [ -x "$$f" ]; then echo "$$f"; exit; fi; done; done)
endif
need-uv = @if [ -z "$(UV)" ]; then \
	echo "error: uv is not installed (https://docs.astral.sh/uv/). Install it with" >&2; \
	echo "  macOS, Linux:  curl -LsSf https://astral.sh/uv/install.sh | sh" >&2; \
	echo "  Windows:       powershell -ExecutionPolicy ByPass -c \"irm https://astral.sh/uv/install.ps1 | iex\"" >&2; \
	exit 1; fi

# The app is built from an environment of its own, with only what its window needs. The one for work on the
# app (.venv) also has the models' libraries, more than 1 GB, which the app downloads itself.
build-uv  = UV_PROJECT_ENVIRONMENT=build/env "$(UV)"
build-run = $(build-uv) run --no-sync python

.DEFAULT_GOAL := help
.PHONY: help install env run test check icons pins app package dmg signing-key clean distclean

help: ## Show this list
	@awk 'BEGIN {FS = ":.*## "} /^[a-z-]+:.*## / {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

install: ## Create .venv with everything for work on the app, the models' libraries included
	$(need-uv)
	"$(UV)" sync --frozen

env: ## Create or update the Python environment the app is built from (build/env)
	$(need-uv)
	$(build-uv) sync --frozen --no-default-groups

run: ## Start the app from its source
	$(need-uv)
	"$(UV)" run --frozen python -m kontholab

test: ## Run the test suite
	$(need-uv)
	"$(UV)" run --frozen python -m pytest -q

check: ## Let the app check itself, from its source
	$(need-uv)
	"$(UV)" run --frozen python -m kontholab --self-check

icons: env ## Draw the icons again after changing kontholab/ui/icon.svg (on a Mac)
	$(build-run) packaging/make_icons.py

pins: ## Write down again which libraries the app downloads, after changing them
	$(need-uv)
	"$(UV)" run --frozen python packaging/pin_runtime.py

app: env ## Build only the app: dist/VoicelyLab.app, or the folder dist/VoicelyLab
	$(build-run) packaging/build_app.py --app-only --bundle-id $(BUNDLE_ID)

package: env ## Everything for a release: the app and its .dmg / setup .exe + .zip / .deb + .tar.gz
	$(build-run) packaging/build_app.py --bundle-id $(BUNDLE_ID)

dmg: package ## The same as package (the Mac's disk image is part of it)

signing-key: env ## Make the key that signs the Mac app, once (see README.md)
	$(build-run) packaging/mac_signing.py

clean: ## Remove what was built, and caches
	rm -rf ./build ./dist ./.pytest_cache ./.ruff_cache
	find ./kontholab ./packaging ./tests -name __pycache__ -type d -prune -exec rm -rf {} +

distclean: clean ## Also remove .venv
	rm -rf ./.venv
