# Knowledge architecture method

This reference is for substantial redesigns. The main Skill is sufficient for routine maintenance.

## 1. Model the problem before choosing the structure

Build a small task set from real work. A useful task record contains:

| Field | Meaning |
|---|---|
| Task / trigger | What the agent is asked to do or what symptom it sees |
| Decision | What it must determine before acting |
| Primary knowledge | The minimum units normally needed |
| Co-read dependency | A unit almost always needed with the primary |
| Conditional dependency | Read only when a named condition is true |
| Evidence | Exact source, test, decision, or run to inspect |
| Risk | Consequence if a condition is missed |

Do not enumerate every imaginable task. Start with recurring work, high-risk paths, and observed retrieval failures. If task history is unavailable, label the sample as provisional.

## 2. Represent the knowledge system as a lightweight network

Think in terms of nodes and typed relationships:

- **Task → primary knowledge**: first destination for that task.
- **Task → conditional knowledge**: activated by an explicit condition.
- **Knowledge → evidence**: source code, tests, approved decisions, or historical record.
- **Knowledge → authority**: which source owns the current rule.
- **Knowledge → supersedes**: what a decision or document replaced.

This model need not become a graph database. A route table with links and conditions is usually cheaper to author, read, and maintain. Use a graph only if the number or complexity of relationships makes a table hard to reason about.

## 3. Decide knowledge-unit boundaries

Use multiple signals rather than a single threshold.

**Lean toward merging when:**
- The same real tasks repeatedly read the units together.
- They describe one coherent decision or lifecycle.
- They share authority, owner, and update cadence.
- Combining them avoids repeated context without creating an oversized unit.

**Lean toward splitting when:**
- Many tasks use one unit without the other.
- The units have different authorities, owners, or change rates.
- A combined unit contains substantial conditional material most readers do not need.
- A stable section anchor can support precise retrieval.

**Do not split merely because:**
- There is a separate source file, class, feature name, or heading.
- A document crosses an arbitrary character limit.
- A concept can be given its own filename.

**Do not merge merely because:**
- Two concepts share vocabulary.
- They happen to appear in the same UI or code module.
- A single task can theoretically touch both.

Keep a rule, the premise that changes its meaning, its exception, and its consequence together. A high-risk rare condition may deserve a dedicated route even if it is seldom read.

## 4. Design routes as task contracts

A useful route is concise and actionable:

| Task trigger | Primary unit(s) | Add only if… | Evidence |
|---|---|---|---|
| Change a user-visible workflow | Product contract | Data, permissions, or persistence changes → technical contract | Relevant code and regression |
| Diagnose a concurrency defect | Concurrency contract | A user-visible rule changes → product contract | Call chain and interleaving test |
| Change a shared field | Data contract | Display or AI write path changes → UI/authority contract | Schema, migration, tests |

The examples are illustrative, not a required project taxonomy.

Routes should:
- Select one specialist route for single-domain work and a cross-domain route only when both domains change.
- Resolve conditions before loading optional units.
- Avoid repeating L2 facts.
- Permit direct jumps to a known unit or evidence location.
- State exclusions only when they prevent a recurring, costly misroute.

If the route itself becomes a large document, split it by task family or entry signal. Do not create one route per trivial task.

## 5. Choose the disclosure mechanism that fits the host

Possible mechanisms, from simplest to more involved:

1. One global index with explicit links.
2. Specialist task routes plus conditional cross-domain routes.
3. Path-specific instructions for code areas when the host supports them.
4. A generated repository map for symbol/dependency discovery.
5. Search or semantic retrieval when static routes no longer cover the task space.

Do not assume every Chat, Work, IDE, or CLI host automatically loads nested instructions or Skills. Verify its actual discovery behavior. Keep project constraints separate from optional Skills and tool permissions.

## 6. Measure the whole task, not an isolated file

For each task, capture where feasible:

- Loaded route and knowledge text (characters/bytes and actual tokens if exposed).
- Source/test excerpts and tool-returned content.
- Number of retrieval calls and repeated reads.
- Time to obtain sufficient context and total task time.
- Correct decision, missed conditions, false dependencies, and rework.
- Cost to maintain the route and its linked units.

Compare the same tasks and baseline. Separate:
- Full-file reading from known-section reading.
- Warm sessions (context already available) from cold starts.
- Single-domain from cross-domain tasks.
- Actual measurements from estimates.

A smaller document can still increase total cost if it forces extra lookups. A slightly larger self-contained unit can be cheaper when it avoids repeated retrieval. Correctness and high-risk recall are gates; only compare cost after they are preserved. Do not combine metrics from different task sets or counting methods into a single savings percentage.

## 7. Maintain without turning every edit into a redesign

**Routine update:** change the authoritative unit, its affected route, and relevant links/tests.

**Revisit architecture when evidence shows:**
- The same task repeatedly reads several units that should be co-located.
- A route repeatedly sends agents to irrelevant material.
- Agents repeatedly miss a condition located elsewhere.
- Conflicting authorities or stale routes cause wrong decisions.
- New domains or task families change the co-read pattern.
- The cost of maintaining the current route exceeds its retrieval benefit.

When revising, preserve the previous route and evaluation basis in Git/PR history. Keep useful source material; remove it from default reading paths rather than deleting evidence.

## 8. Lessons from the Weibu case

The current Weibu work illustrates several transferable choices:

- Product intent and technical implementation need separate authority, even when a task must read both.
- Product-only, technical-only, and cross-domain tasks benefit from different entry routes.
- Product knowledge can be split by independently used decision areas; technical knowledge can be grouped by task-level co-reading rather than source-file boundaries.
- A cross-domain route should link to the two authoritative units and conditional dependencies, not restate their rules.
- The four labels L0–L3 are useful for describing knowledge responsibility, but the route is a network and agents may jump directly to a known unit or evidence.
- The current PR #19/#20 comparisons are static/character-based evidence, not proof of actual model-token or blind-task improvements. Keep their task sets and counting methods separate.

These are case observations, not universal rules. A different project may need a flatter index, path-specific instructions, generated maps, or another arrangement.
