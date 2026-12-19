---
name: atomic-design-principles
description: >-
  Apply atomic modularity and bottom-up composition across systems, scripts, backend,
  and UI code, enforcing a <= 500-line ceiling per business/logic source file while
  preserving clean information-hiding seams. Use when structuring new features,
  refactoring large files, designing UI components, or auditing module boundaries.
metadata:
  category: coding-standards
  adapted_from: >-
    skills.sh: jwilger/agent-skills (atomic-design),
    thebushidocollective/han (atomic-design-fundamentals, structural-design-principles),
    lingzhi227/agent-research-skills (atomic-decomposition)
---

# Atomic Design & Modularity Principles

Build systems and interfaces bottom-up from small, single-purpose, independently verifiable units composed into deeper modules—keeping every business/logic source file readable as one coherent unit.

## Single-File Length Budget (`<= 500` Lines)

- **Hard ceiling**: any new or substantially refactored **business/logic source file** (controllers, services, domain tools, daemons, CLI scripts, UI modules) must stay **<= 500 lines** (`wc -l`).
- **Soft refactor cue**: around **350–400 lines**, evaluate whether a second cohesive responsibility has emerged and extract it along a clean seam before the file bloats.
- **Pragmatic scope exemptions**: do not artificially split generated files, upstream manifests (`default.xml`), unified diffs (`*.patch`), immutable release artifacts (`releases/`), pure static data tables/fixtures, or vendored third-party code.
- **Legacy file ratchet**: if an existing business file already exceeds 500 lines (e.g., `scripts/wsl2.py`), do not let edits push it higher; when making substantial changes, extract a self-contained collaborator along an information-hiding seam.

## Bottom-Up Atomic Composition Hierarchy

Each layer depends **only downward** (acyclic DAG) and exposes a clear contract to the layer above:

| Layer | Systems / Business Code | UI (Android Settings / Web) | Rules |
| --- | --- | --- | --- |
| **0. Primitives** | Constants, schemas, types, pure validators (`require`, parsers) | Design tokens (colors, spacing, typography, dimensions) | Zero upward imports; single source of truth |
| **1. Atoms** | Small pure operations, single-resource OS/Git/sysfs helpers | Indivisible controls (button, switch, label, icon) | One clear job; trivially unit-testable |
| **2. Molecules** | Cohesive single-capability units composing atoms (e.g., sparse image reader, thermal hysteresis step) | Reusable composite controls (preference row, form field with validation) | Own one hidden invariant or interaction pattern |
| **3. Organisms / Orchestrators** | Workflow coordinators exposing a **deep module** interface (e.g., OTA signer, sideload verifier) | Feature sections / preference screens | Coordinate molecules; inject I/O and dependencies at seams |

## Splitting Without Fragmentation (Harmony With Software Design Philosophy)

Never split a file merely by line count or execution phase ("part1.py / part2.py")—that produces shallow pass-through wrappers ("classitis") and information leakage.

- **Split on ownership & knowledge boundaries**: extract a module when it encapsulates a distinct data representation, protocol, hardware/OS contract, or independent reason to change.
- **Keep tightly coupled state together**: if two functions share an internal invariant or lock and cannot be understood apart, keep them in the same module until a genuine boundary exists.
- **Compose, don't inherit**: prefer function/struct/slot composition and dependency injection over deep inheritance trees or god-object flags.
- **Verify via the seam**: if testing a unit requires mocking half the internals of another file, the seam is in the wrong place.

## Quick Verification Before Finishing

1. Check line counts on all created or modified business source files (`wc -l <files>`), confirming `<= 500` lines (or net reduction on legacy >500-line files).
2. Confirm imports form an acyclic downward flow (no circular imports or upward reaching into orchestrators from primitives/atoms).
3. Confirm each extracted file passes the deletion test from `software-design-philosophy`—it owns real responsibility rather than forwarding arguments.
