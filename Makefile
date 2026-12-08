.PHONY: check lint test install spike

check: lint test

lint:
	cd engine && uv run ruff check src tests && uv run mypy src

test:
	cd engine && uv run pytest -q

install:
	./scripts/install.sh

spike:
	@echo "Uso: uv run --project engine python scripts/spike_pdf.py <pdf> --pages 43,44,49,53"
