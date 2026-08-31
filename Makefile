.DEFAULT_GOAL := help
PY := backend/.venv/Scripts/python.exe
ifeq ($(OS),Windows_NT)
  PY := backend/.venv/Scripts/python.exe
else
  PY := backend/.venv/bin/python
endif

.PHONY: help setup backend-setup frontend-setup dev-backend dev-frontend test lint seal unseal ip-status docker-up docker-down

help: ## show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

setup: backend-setup frontend-setup ## install everything

backend-setup: ## create venv + install backend deps
	python -m venv backend/.venv
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -r backend/requirements-dev.txt

frontend-setup: ## install frontend deps
	cd frontend && npm install

dev-backend: ## run FastAPI with autoreload (:8000)
	cd backend && .venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8000

dev-frontend: ## run Vite dev server (:5173)
	cd frontend && npm run dev

test: ## run backend test suite
	cd backend && .venv/Scripts/python.exe -m pytest -q

lint: ## ruff check backend
	cd backend && .venv/Scripts/python.exe -m ruff check app tools tests

seal: ## seal proprietary module (needs DT_IPVAULT_KEY)
	cd backend && .venv/Scripts/python.exe -m tools.ipvault seal

unseal: ## unseal proprietary module (needs DT_IPVAULT_KEY)
	cd backend && .venv/Scripts/python.exe -m tools.ipvault unseal

ip-status: ## show protected IP zone status
	cd backend && .venv/Scripts/python.exe -m tools.ipvault status

docker-up: ## build & run the full stack (dashboard on :8080)
	docker compose up --build -d

docker-down: ## stop the stack
	docker compose down
