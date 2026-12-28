---
name: brainstorming
description: Use when requirements are unclear, a requested change has multiple valid approaches, or the user wants to shape an idea before implementation.
---

# Brainstorming

Use this skill as the active clarification gate for new requirements. Turn an idea into a clear change request before decision-anchor, planning, fixed-agent dispatch, or code changes begin.

## Flow

1. Read only the context needed to understand the project area: `AGENTS.md`, `task next --json`, Skill command manifests, relevant spec indexes, and `.cowork-flow/spec/guides/index.md` when the idea involves cross-layer design, reuse, state flow, permissions, or unclear implementation boundaries.
2. Use guide material to shape requirements, options, and implementation boundaries before task artifacts are written; carry selected conclusions into acceptance criteria or the next planning handoff.
3. State the goal, non-goals, assumptions, scope boundary, success criteria, and the smallest useful scope.
4. Identify independent unknowns while clarifying: split candidate read-only investigation questions by constraint and acceptance counterexample instead of making one serial chain. A shared acceptance bar does not make those questions sequential. With no active task, only list the candidate questions; after task creation, `task-planning` decides whether they run in one batch.
5. Ask one high-value question only when the answer cannot be inferred safely; otherwise proceed with explicit assumptions.
6. Present 2-3 viable approaches when trade-offs matter, with a concrete recommended direction.
7. Do not write decision-anchor, planning, or fixed-agent dispatch input until the direction and acceptance criteria are clear.
8. For L1/L2 work, create or update task and decision artifacts required by runtime gates and `.cowork-flow/spec/` after the clarification output is stable.
9. Hand off to `task-planning` when the requested behavior and acceptance criteria are clear.

## Output

Keep the result practical:

- Goal.
- Non-goals.
- Key assumptions.
- Scope boundary, including in-scope and out-of-scope work.
- Recommended direction and rejected alternatives.
- Acceptance criteria.
- Candidate read-only investigation questions, split into independent constraints or acceptance counterexamples when more than one remains; with no active task, list them for handoff instead of dispatching.
- Open questions, risks, or blockers, with their impact on the next step.

Do not implement during brainstorming unless the user explicitly changes the request to a direct edit.
