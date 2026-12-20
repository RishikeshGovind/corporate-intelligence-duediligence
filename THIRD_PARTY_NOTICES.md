# Third-Party Notices

This platform incorporates design patterns, algorithms, and compatible open-source libraries from the following projects. All original copyright and licence notices are preserved below.

---

## 1. Software Patterns & Adapted Components

### OpenCheck (`StephenAbbott/opencheck`)
- **Licence:** MIT License
- **Copyright:** Copyright (c) 2026 Stephen Abbott Pugh
- **Adopted/Adapted Concepts:** Companies House list-pagination completeness verification (`_list_is_whole`), unfollowed corporate PSC skip-reason taxonomy, and mechanical citation validation (`validate_narrative` pattern).

### Registry MCP (`foretak/registry-mcp`)
- **Licence:** MIT License
- **Copyright:** Copyright (c) 2026 Kim
- **Adopted/Adapted Concepts:** Async `httpx` Companies House client architecture, 600 requests / 5 minutes token-bucket rate limiter, and raw upstream JSON caching prior to mapping.

### Multitool (`WillJK95/multitool`)
- **Licence:** MIT License
- **Copyright:** Copyright (c) 2025 Crown Copyright (Created by William Kenny)
- **Adopted/Adapted Concepts:** UK corporate financial ratio and insolvency indicator heuristics.

### Pravda (`opensanctions/pravda`)
- **Licence:** MIT License
- **Copyright:** Copyright (c) 2026 OpenSanctions
- **Adopted/Adapted Concepts:** Immutable evidence snapshot model, SHA-256 content hashing, and HTTP capture metadata preservation.

### TCAML Framework (`tomcustos/tcaml-framework`)
- **Licence:** MIT License
- **Copyright:** Copyright (c) 2026 Tom Custos
- **Adopted/Adapted Concepts:** Deterministic stage-gate state machine (`GateMachine`) separating LLM explanation from human approval control, and interchangeable OpenAI-compatible model provider pattern.

### Promptfoo & Evil MCP Server (`promptfoo/promptfoo`, `promptfoo/evil-mcp-server`)
- **Licence:** MIT License
- **Copyright:** Copyright (c) 2025 Promptfoo
- **Adopted/Adapted Concepts:** Prompt-injection and malicious tool-response adversarial test vectors.

---

## 2. Excluded Repositories (Not Adopted)

The following repositories were inspected during the repository audit and **excluded** from code reuse:
- `stefanoamorelli/companies-house-mcp` — Excluded due to **AGPL-3.0** licence.
- `openownership/bods-uk-psc-pipeline` — Excluded due to **AGPL-3.0** licence.
- `opensanctions/funes` — Excluded due to missing/unclear software licence.
- `Ethosbtc/sanctions-screening` — Excluded from code reuse due to missing software licence.
