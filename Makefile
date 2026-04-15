SHELL := /bin/zsh

ifneq (,$(wildcard .env))
include .env
export
endif

COMPOSE ?= docker compose
API_PORT ?= 8000
API_URL ?= http://localhost:$(API_PORT)
SKILL_ID ?= documentacao-produto
TOP_K ?= 5

.PHONY: help up up-ollama down restart build rebuild ps logs logs-api logs-worker \
	health scan-local reindex-local search ask preview check

help: ## Lista comandos disponíveis
	@echo "Comandos de desenvolvimento (flui-skillrag):"
	@awk 'BEGIN {FS = ":.*##"} /^[a-zA-Z0-9_-]+:.*##/ {printf "  %-14s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

up: ## Sobe API + worker em background
	$(COMPOSE) up --build -d

up-ollama: ## Sobe API + worker com provider Ollama
	LLM_PROVIDER=ollama $(COMPOSE) up --build -d

down: ## Para e remove containers/rede
	$(COMPOSE) down

restart: down up ## Reinicia stack completa

build: ## Build das imagens
	$(COMPOSE) build

rebuild: ## Rebuild sem cache
	$(COMPOSE) build --no-cache

ps: ## Mostra status dos serviços
	$(COMPOSE) ps

logs: ## Logs de todos os serviços
	$(COMPOSE) logs -f --tail=150

logs-api: ## Logs apenas da API
	$(COMPOSE) logs -f --tail=150 api

logs-worker: ## Logs apenas do worker
	$(COMPOSE) logs -f --tail=150 worker

health: ## Verifica health da API
	@curl -fsS $(API_URL)/v1/health && echo

scan-local: ## Dispara varredura da pasta content/
	@curl -fsS -X POST $(API_URL)/v1/ingestion/local/scan \
		-H 'content-type: application/json' && echo

reindex-local: ## Força reindexação de todos os markdowns da pasta content/
	@curl -fsS -X POST "$(API_URL)/v1/ingestion/local/scan?force_reindex=true" \
		-H 'content-type: application/json' && echo

search: ## Busca semântica (uso: make search q="sua pergunta")
	@test -n "$(q)" || (echo "Uso: make search q=\"mercado livre\"" && exit 1)
	@curl -fsS -X POST $(API_URL)/v1/search \
		-H 'content-type: application/json' \
		-d '{"query":"$(q)","top_k":$(TOP_K)}' && echo

ask: ## Pergunta via endpoint de skill (uso: make ask q="..." [SKILL_ID=minha-skill])
	@test -n "$(q)" || (echo "Uso: make ask q=\"sua pergunta\" [SKILL_ID=minha-skill]" && exit 1)
	@curl -fsS -X POST $(API_URL)/v1/skills/$(SKILL_ID)/ask \
		-H 'content-type: application/json' \
		-d '{"query":"$(q)","top_k":$(TOP_K)}' && echo

preview: ## Preview da limpeza de um doc (uso: make preview id=<uuid> [chunks=1])
	@test -n "$(id)" || (echo "Uso: make preview id=<uuid> [chunks=1]" && exit 1)
	@curl -fsS "$(API_URL)/v1/documents/$(id)/preview$(if $(chunks),?include_chunks=true,)" && echo

check: ## Checagem rápida de sintaxe Python
	python3 -m compileall app tests
