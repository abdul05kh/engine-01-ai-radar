# Skill 01: Trend Scout (`Future Signal AI`)

## Objective
Discover 3 genuinely useful, free, open-source AI or developer repositories trending right now on GitHub.

## Data Source
Query the public GitHub Search API (no auth required for basic queries, optional `GITHUB_TOKEN` for higher rate limits):
```
https://api.github.com/search/repositories?q=created:>YYYY-MM-DD&sort=stars&order=desc&per_page=30
```
Use a rolling 7-day lookback window (`YYYY-MM-DD` = UTC today minus 7 days). If fewer than 3 AI/dev repos qualify, widen to 14 days or include `topic:ai` / `topic:llm` / `topic:developer-tools`.

## Selection Criteria
1. **Free & Open-Source**: Prefer permissive licenses (MIT, Apache-2.0, BSD-3-Clause) or clearly free developer tooling. Reject paid-only wrappers or spammy awesome-lists with no code.
2. **Genuinely Useful AI / Dev Tooling**: CLI utilities, local inference tools, agent frameworks, code assistants, MCP servers, RAG/vector tools, developer productivity tools.
3. **Signal Filtering**:
   - Skip repos with empty descriptions, non-English-only READMEs without utility context, or obvious star-farming templates.
   - Normalize `repo_name` (`owner/repo`), `stars` (integer), `html_url`, `language`, and concise `tagline`.
4. **Output**: Pass the top 3 curated repositories to the Re-Hook Director (`02_director_grammar.md`) to construct `work/director_sheet.json`.
