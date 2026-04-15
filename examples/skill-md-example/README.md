# Exemplo de Skill em Markdown (Documentação de Produto)

Arquivo principal: `SKILL.md`.

## Como aplicar na sua skill atual
1. Copie o conteúdo de `SKILL.md` para o seu arquivo de skill real.
2. Ajuste o identificador no endpoint `/v1/skills/documentacao-produto/ask` se quiser outro nome.
3. Suba o SkillRAG local:
   - `docker compose up --build`
4. Faça uma pergunta real do seu contexto e execute o `curl` de busca (`/v1/search`).
5. Responda usando os resultados e inclua `Fontes`.

## Dica
Se seu produto tiver módulos (ex: faturamento, usuários, permissões), você pode duplicar este modelo e criar uma skill por módulo, mantendo as mesmas regras obrigatórias de fonte e fallback.
