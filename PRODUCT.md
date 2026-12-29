# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- Primary: developers already using AI coding agents (Codex, Claude Code, OpenCode, ZCode, Qoder, Kimi Code, DeepSeek Harness, Pi) on repository work that spans multiple steps, sessions, or people. (Inferred from README and `docs/direction.md`; structured interview unavailable in this mode.)
- Secondary: technical leads and maintainers evaluating whether a project can keep task state, scope, and review evidence consistent across sessions, hosts, and contributors. (Inferred from README and `docs/team.md`.)

## Product Purpose

Give AI coding assistants a project-native collaboration workflow. Goals, plans, allowed file scope, verification evidence, and review receipts stay inside the repository, so a new session, host, or collaborator continues from the same facts instead of reconstructing progress from chat history. Success means a task can be resumed and checked against its current change set without relying on a single conversation or host.

## Positioning

cowork-flow is not a coding agent, model, task execution engine, or project scaffold. It is a fact layer and lifecycle gate inside the project: `cowork-flow` does not constrain how a model thinks; it guarantees that any agent on any host, in any session, starts from the same authoritative facts. (From `docs/direction.md`.)

## Operating Context

- CLI installed from npm as `cowork-flow`, invoked as `cwf`; Node.js 20+ is required and generated project scripts need Python 3.10+.
- Initialization adds `AGENTS.md`, `.cowork-flow/`, and host integration files without rewriting application code.
- `./.cowork-flow/run task next` routes the assistant to the current lifecycle step: goal and acceptance criteria, plan and file boundaries, scoped implementation, evidence, independent review receipt, completion, and archive.
- A task’s durable artifacts include `decision-anchor.md`, `implement.jsonl`, `evidence.jsonl`, and `review.jsonl`, plus the bound plan.
- Parallel implementation is allowed only for independent slices with disjoint owned paths; verification and review wait for the real change set.

## Capabilities and Constraints

- Supported hosts: Codex, Claude Code, OpenCode, ZCode, Qoder, Kimi Code, DeepSeek Harness, Pi.
- Stated workflow stages shown in the site: Goal (`decision-anchor.md`), Plan (`plan.md`), Scope (`implement.jsonl`), Implement (`owned paths`), Review (`review.jsonl`).
- Review receipts bind to a changed fingerprint; edits after review make an old receipt stale.
- The public site is static HTML, CSS, and classic deferred JavaScript under `site/`, deployed by GitHub Pages. The Chinese and English home pages work offline and from `file://`: no remote images, fonts, scripts, styles, or network requests. The 404 page uses root-absolute `/cowork-flow/...` paths so it still resolves assets when GitHub Pages serves it for arbitrary missing URLs; it targets that deployed project base path rather than `file://`.
- Chinese and English pages must keep identical section IDs and interactive controls; five route tabs, eight host names, three install/setup commands, theme persistence under `cwf-theme`, system-preference fallback, keyboard navigation, and copy buttons are tested contracts.
- Do not claim performance speedups, customer adoption, benchmarks, or capabilities not supported by repository docs. The earlier parallel-dispatch evaluation did not establish a wall-clock speedup.

## Brand Commitments

- Name: `cowork-flow`. Brand mark `site/assets/mark.svg` keeps its independent `#c23a18` stroke so it remains visible on both themes.
- Voice: direct, concrete, engineering-minded; describe mechanisms and evidence rather than grand promises. Chinese is the primary site language with an equivalent English page.
- Confirmed by the user on 2026-12-28: “重新设计下 github page页面，去除ai味” (redesign the GitHub Pages site and remove the AI-flavored look).
- Confirmed by the user on 2026-12-29: the replacement “engineering submittal drawing set” still felt unattractive (“这个page页面的风格我还是觉得不好看，希望你重新设计下”), so the site must leave that visual world entirely rather than polish it.
- Inferred constraint for this redesign: keep product facts, required sections, host list, commands, bilingual parity, and existing interactive/offline contracts; replace the visual world and narrative arrangement rather than patching the old one.
- Anti-reference: the earlier dark-green ground, orange route line, stacked rounded cards, and generic AI landing-page slogans are evidence of what to leave behind. Avoid gradient text, glassmorphism/glow, icon-card grids, metric-hero templates, fake dashboards, and interchangeable marketing copy.
- Anti-reference from the 2026-12-29 rejection: cold drafting-paper ground, engineering frames/title blocks/sheet numbers, oversized heavy Chinese sans headlines on a yellow highlighter slab, dense all-caps engineering labels, and a tilted red stamp carrying the hero. Do not inherit those tokens, components, or vocabulary.
- Agreed replacement world for the next build: **Clothbound Field Ledger** — a deep ultramarine clothbound cover over a cold linen desk, warm uncoated paper pages, a vermilion ribbon marking the live page, five restrained color-registration plates for task stages, editorial serif display type, humanist sans UI, soft paper depth, and a single vermilion receipt seal used sparingly.

## Evidence on Hand

- `README.md`, `README.en.md`: product description, supported hosts, setup commands, daily use, troubleshooting, docs.
- `docs/direction.md`, `docs/direction.en.md`: approved positioning, settled trade-offs, explicit non-goals, and evaluation boundaries.
- `docs/hosts.md`, `docs/team.md`, `docs/architecture.md`, `docs/evaluation.md`: host setup, team collaboration, architecture, and evaluation facts.
- `package.json`: package name `cowork-flow`, version `2.10.1`, Node engine `>=20`, MIT license.
- `site/**`: incumbent static site and assets (evidence/anti-reference, not visual authority for the replacement).
- `test/site.test.js`, `test/eol.test.js`, `test/docs.test.js`: machine-checked site, metadata, interaction, the local-only, and line-ending contracts.
- No customer logos, testimonials, adoption metrics, or benchmark claims are available for marketing use; do not invent them.

## Product Principles

1. Facts live in the project, not in chat memory.
2. State is authoritative only when it is both human-readable and machine-checkable.
3. Review evidence binds to the actual change set; stale evidence must not pass as current.
4. Parallel work needs disjoint ownership, and convergence happens before acceptance.
5. Stay host-agnostic and leave existing project structure and custom rules intact.

## Accessibility & Inclusion

- Semantic landmarks, one `h1` per page, skip link, keyboard-operable tabs and mobile navigation, visible focus states, and `aria-selected`/`aria-expanded`/`aria-pressed` state updates.
- Honor `prefers-color-scheme` and persist explicit light/dark choices; honor `prefers-reduced-motion`.
- Target WCAG AA contrast for body and interactive text in both themes; do not rely on color alone for state.
- All meaningful controls and content must remain available without JavaScript; enhancements may not block reading.

## Interview Status

- Structured user-input probing returned `request_user_input is unavailable in Default mode` in the preceding design session.
- Therefore the primary audience, preservation boundary, and “AI-flavored” negatives are inferred from the repository plus the user's explicit briefs and the 2026-12-29 rejection; they are labeled as inferred above rather than presented as answered interview facts.
