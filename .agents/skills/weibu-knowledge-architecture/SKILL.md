---
name: weibu-knowledge-architecture
description: "Design or evolve an AI-facing project knowledge system when agents repeatedly load irrelevant material, miss cross-document constraints, face conflicting or stale sources, or onboarding/context cost is high. Map real tasks to minimal sufficient context, choose knowledge boundaries and conditional routes, and validate end-to-end retrieval cost. Not for routine copyediting or one-off fact lookup."
---

# Knowledge architecture

Optimize the context needed to complete tasks, not the number or length of documents. Design for this project's real work; do not assume a fixed hierarchy, directory tree, graph database, or retrieval technology.

## Use this skill when

- A project is new to AI collaborators or has scattered, duplicated, stale knowledge.
- Repeated tasks require opening many documents to reconstruct the same rules.
- Agents miss conditions split across domains, or load large amounts of irrelevant context.
- A new domain or repeated task pattern makes the current routes inadequate.

For a small edit to one known knowledge unit, update that unit and its affected links; do not redesign the whole system.

## Method

1. **Start from tasks.** Sample real recurring work from issues, PRs, incidents, support questions, and prior agent sessions. Include ordinary, cross-domain, and high-consequence edge cases. Record what an agent actually needs to decide and verify.
2. **Map the sources.** Separate user-approved intent, current implementation, architecture decisions, engineering rules, validation evidence, historical material, and executable Skills. Identify the authority and freshness of each. Never turn an inference or current code behavior into approved product intent.
3. **Map task-to-knowledge relationships.** For each task, identify primary knowledge, knowledge that is normally co-read, conditional dependencies, and exact evidence. Treat this as a network of task/knowledge relationships, not necessarily a tree. A small route table is often enough; a persisted graph is not required.
4. **Choose knowledge-unit boundaries.** Group material when real tasks repeatedly need it together and its semantics, authority, and maintenance lifecycle fit. Split when tasks use it independently, co-reading is rare, ownership or change cadence differs, or a unit becomes costly to load. Keep conditions, exceptions, and consequences with the rule they qualify. Preserve rare, high-risk constraints.
5. **Choose the simplest useful architecture.** A compact index, task routes, focused knowledge units, and precise source links may be sufficient. L0/L1/L2/L3 can describe global constraints, routing, effective knowledge, and evidence, but are optional labels—not a mandatory reading sequence. Allow direct access when the needed unit or code location is already known.
6. **Route conditionally.** A route should identify the task trigger, primary unit(s), conditions that add other units, and evidence to inspect when implementation or verification is involved. Link to knowledge; do not copy its rules into every route. Do not recursively load every link or every domain by default.
7. **Validate end-to-end cost.** Preserve decision correctness and critical-condition coverage first. Compare the same representative tasks against the prior system. Count all context needed: route text, loaded knowledge, source/test excerpts, tool outputs, repeated reads, and navigation calls. Record elapsed time when available. Distinguish actual model tokens from character/byte proxies; keep incompatible task sets and counting methods separate. Optimize total task cost, not file length alone.
8. **Maintain from evidence.** Update routes when a task repeatedly needs an unlisted dependency; merge or split units when real co-reading patterns justify it; retire stale routes without deleting historical evidence. Change one structural factor at a time where practical. Routine knowledge edits should not trigger a full architecture review.

## Design rules

- Project facts and the method for working with them are different assets. Keep Skills as independently discoverable capabilities, not as another copy of project knowledge.
- A cross-domain task may need product intent and technical invariants together; keep their authority distinct and connect them through a route.
- Frequency is not the only grouping signal: semantic completeness, ownership, freshness, risk, and cost also matter.
- Prefer explicit Markdown routes and precise anchors at small scale. Introduce search indexes, embeddings, generated maps, or graph infrastructure only when measured retrieval failures justify their maintenance cost.
- Keep the result compact. Explain a constraint once at its authoritative location; repeat only the minimum needed for a unit to remain independently usable.

For detailed design decisions, route patterns, cost accounting, and maintenance triggers, read [the architecture method](references/architecture-method.md) only when undertaking a substantial knowledge-system change. For wording and evidence-grounded drafting of an individual knowledge unit, use a content-refinement method separately when available; this Skill governs what to read and how to organize it, not sentence-level editing.
