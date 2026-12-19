---
name: software-design-philosophy
description: >-
  Manage software complexity using John Ousterhout's "A Philosophy of Software Design":
  deep modules, information hiding, downward complexity absorption, defining errors out
  of existence, strategic programming, and high-signal design comments. Use during
  module/API design, refactoring, architecture discussions, or design reviews.
metadata:
  category: coding-standards
  adapted_from: >-
    skills.sh: wondelai/skills (software-design-philosophy),
    luoling8192/software-design-philosophy-skill,
    mattpocock/skills (codebase-design)
---

# Software Design Philosophy

The core job of design is **managing complexity**—anything in a system's structure that makes it hard to understand or modify safely. Evaluate design choices by whether they reduce three symptoms: **change amplification**, **cognitive load**, and **unknown unknowns** (the most dangerous), caused by hidden **dependencies** and **obscurity**.

## Core Judgment Principles

### 1. Build Deep Modules (Leverage & Locality)
- A **deep module** hides substantial capability behind a small, clear interface (signature + invariants + error modes). Callers gain leverage; maintainers gain locality.
- Apply the **deletion test** to suspicious wrappers: if removing a module makes complexity disappear rather than scatter across callers, it is a shallow pass-through—merge or eliminate it.
- Design interfaces for the common case first; avoid bloating APIs with rarely needed knobs.

### 2. Hide Information, Avoid Temporal Decomposition
- Organize modules around **knowledge / design decisions** (data layout, protocol, file format, hardware contract), not execution order ("read -> parse -> validate -> apply" spread across files that all know the same schema).
- **Information leakage**—the same representation or invariant duplicated across multiple modules—is a primary red flag. Consolidate shared knowledge behind one owner.
- Adjacent layers should provide genuinely different abstractions; avoid pass-through methods and pass-through variables threaded across layers that never use them.

### 3. Pull Complexity Downward
- Absorb unavoidable complexity inside the module rather than pushing decisions onto every caller via extra parameters, flags, or configuration options.
- Introduce a seam/abstraction only when real variation or test isolation justifies it ("one concrete implementation is a hypothetical seam; two is a real one").

### 4. Define Errors Out of Existence — Calibrated for Safety
- Reduce exception/error-handling sprawl by choosing clean, total, or idempotent semantics where safe (e.g., cleanup/unset succeeds when already absent; idempotent apply recognizes an already-applied exact state).
- **Critical OS/security calibration**: never use "define errors out of existence" to mask integrity, security, partition-size, hash, permission, or hardware-safety failures. Those paths must remain explicitly **fail-closed** (`require()` / hard error).

### 5. Strategic Over Tactical & Design It Twice
- Spend a modest slice of effort (~10–20%) leaving touched abstractions cleaner rather than bolting on tactical special-case booleans.
- For non-trivial public interfaces or cross-module seams, sketch at least two distinct designs and compare interface simplicity, hidden invariants, and testability before committing.

### 6. High-Signal Comments & Obvious Code
- Let code express *what*; reserve comments for what code cannot express: **interface contracts**, **invariants**, **ordering/locking/timing rationale**, and **cross-module dependencies**.
- Match the surrounding codebase's comment density and naming conventions. If a clear, concise name or interface comment is hard to write, treat it as a design smell.

## Harmony With Atomic Modularity

Deep modules govern **external interface depth**; `.agents/skills/atomic-design-principles/SKILL.md` governs **internal composition and physical file size (`<= 500` lines per business file)**. A deep module can be composed internally from clean atomic helpers without exposing shallow pass-through layers to callers.

## Quick Red-Flag Scan

- Shallow wrapper / pass-through method or variable
- Information leakage across files or temporal decomposition
- Special-case flags bolted onto general interfaces
- Configuration knobs compensating for undecided defaults
- Comments repeating syntax while invariants and "why" go undocumented
