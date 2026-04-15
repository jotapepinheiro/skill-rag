---
name: skill-md-example
description: Skill para responder dúvidas de documentação de produto usando SkillRAG local, com busca semântica, citação de fontes e fallback seguro.
metadata:
  version: "1.0.0"
---

# Skill Real: Documentação de Produto com RAG Local

Esta skill responde perguntas sobre documentação de produto usando o SkillRAG local como fonte primária de contexto.

## Objetivo
- Responder com clareza sobre funcionalidades, fluxos e regras de produto.
- Explicar comportamento esperado, pré-requisitos e limitações.
- Sempre indicar fonte (`content_path` ou `source_uri`).
- Evitar alucinação quando não houver contexto suficiente.

## Escopo
- Explicação de funcionalidades, casos de uso e jornadas do usuário.
- Dúvidas sobre configuração, permissões, planos/limites e comportamento de telas.
- Orientações de operação baseadas em documentação interna (markdown) e conteúdo coletado via Firecrawl.
- Dúvidas de API apenas quando estiverem descritas na documentação de produto.

## Regras obrigatórias
1. Nunca invente fatos fora do contexto retornado pelo RAG.
2. Sempre rode busca antes de responder.
3. Se o contexto for fraco/ausente, responda com transparência e peça refinamento da pergunta.
4. Ao final, inclua seção `Fontes` com os caminhos/URLs usados.
5. Quando houver passo a passo, responda em ordem numerada.

## Fluxo padrão (recomendado)
1. Receba a pergunta do usuário.
2. Rode busca semântica:

```bash
curl -s -X POST http://localhost:8000/v1/search \
  -H 'content-type: application/json' \
  -d '{"query":"{{pergunta_do_usuario}}","top_k":5}'
```

3. Use os itens de `results` para montar uma resposta objetiva e orientada a produto.
4. Finalize com:
- `Fontes:`
- lista com `content_path` ou `source_uri` dos itens utilizados.

## Modo rápido (delegar para o SkillRAG)
Quando quiser delegar a geração inicial da resposta:

```bash
curl -s -X POST http://localhost:8000/v1/skills/documentacao-produto/ask \
  -H 'content-type: application/json' \
  -d '{"query":"{{pergunta_do_usuario}}","top_k":5}'
```

Use `answer` como base e preserve `citations` na resposta final.

## Fallback obrigatório
Se `results` vier vazio (ou sem aderência):
- Responda: `Não encontrei contexto suficiente no RAG para responder com segurança.`
- Peça uma pergunta mais específica (funcionalidade, tela, plano ou fluxo).
- Opcionalmente sugira nova ingestão de conteúdo relevante.

## Formato de resposta recomendado
- Resposta objetiva (3-10 linhas).
- Se necessário, incluir `Passos:` numerados.
- `Fontes:` com 1-5 referências.
- Linguagem de documentação de produto: clara, concreta e sem jargão técnico excessivo.
