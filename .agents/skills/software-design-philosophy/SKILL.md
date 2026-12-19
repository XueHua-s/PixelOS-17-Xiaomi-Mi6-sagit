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

Good design minimizes **complexity**—structural friction that causes **change amplification**, **cognitive load**, and **unknown unknowns** (the most dangerous symptom), driven by hidden **dependencies** and **obscurity**.

## Core Judgment Principles

### 1. Deep Modules Over Shallow Wrappers
- Aim for **deep modules**: rich behavior behind a small, clear interface (signature, invariants, ordering rules, error modes). Callers gain leverage; maintainers gain locality.
- Use the **deletion test** on questionable wrappers: if deleting a module simplifies callers rather than scattering complexity across them, fold or remove it.
- Optimize interfaces for the common call path; keep rare knobs out of the default surface.

### 2. Information Hiding Over Temporal Decomposition
- Organize modules around **knowledge / design decisions** (format, protocol, hardware/OS contract, state invariant), not execution sequence ("read -> validate -> transform" split across files that all know the same schema).
- Treat **information leakage**—the same representation or invariant mirrored in multiple places—as a primary smell to consolidate behind one owner.
- Ensure adjacent layers offer distinct abstractions; avoid pass-through methods and variables threaded through layers that do not use them.

### 3. Pull Complexity Downward
- Absorb unavoidable complexity inside the owning module instead of pushing decisions to callers through extra flags or config options.
- Introduce an abstraction seam when real variation or test isolation earns it ("one concrete implementation is a hypothetical seam; two is a real one").

### 4. Define Errors Out of Existence — Calibrated for Safety
- Simplify control flow with clean, total, or idempotent semantics for benign edge cases (e.g., cleanup succeeding when already absent; idempotent apply recognizing an exact already-applied state).
- **OS & security calibration**: keep integrity, hash, partition-size, permission, and hardware-safety failures strictly **fail-closed** (`require()` / hard error)—never mask real safety faults.

### 5. Strategic Mindset & Brief Alternative Comparison
- Leave touched abstractions slightly cleaner instead of bolting on tactical special-case flags.
- For high-impact interfaces or cross-module seams, briefly weigh at least one genuinely different shape before locking in the contract.

### 6. High-Signal Comments & Obvious Code
- Reserve comments for what code cannot express: **interface contracts**, **invariants**, **ordering/locking rationale**, and **cross-module couplings**.
- Match the surrounding codebase's naming and comment density. When a clear name or brief interface doc is hard to write, revisit the abstraction.

## Harmony With Atomic Modularity

Deep modules govern **external interface depth**; `.agents/skills/atomic-design-principles/SKILL.md` governs **internal composition and physical file size (`<= 500` lines per business file)**. Compose deep modules internally from clean atomic units without exposing shallow pass-through wrappers.
