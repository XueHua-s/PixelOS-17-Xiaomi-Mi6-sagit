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

Compose systems and UI bottom-up from small, single-purpose, testable building blocks arranged behind deep module interfaces—keeping every business/logic source file readable as one coherent unit.

## Single-File Length Budget (`<= 500` Lines)

- **Hard ceiling**: new or substantially refactored **business/logic source files** (controllers, services, tools, daemons, CLI scripts, UI modules) stay **<= 500 lines** (`wc -l`).
- **Soft refactor cue**: around **350–400 lines**, check whether a second cohesive responsibility has emerged and extract it along an ownership seam before the file bloats.
- **Pragmatic exemptions**: do not artificially slice generated outputs, upstream manifests (`default.xml`), unified diffs (`*.patch`), immutable release snapshots (`releases/`), pure static data tables/fixtures, or vendored third-party code.
- **Legacy ratchet**: if an existing business file already exceeds 500 lines (e.g., `scripts/wsl2.py`), avoid growing it further; on substantial edits, extract a cohesive collaborator along a real knowledge boundary.

## Bottom-Up Atomic Composition Hierarchy

Keep dependencies **acyclic and downward-only** from orchestrators to primitives:

| Layer | Systems / Business Code | UI (Android Settings / Web) | Role |
| --- | --- | --- | --- |
| **0. Primitives** | Constants, schemas, types, pure validators (`require`, parsers) | Design tokens (colors, spacing, typography, dimensions) | Single source of truth; zero upward imports |
| **1. Atoms** | Focused pure functions, thin OS/Git/sysfs helpers | Indivisible controls (button, switch, label, icon) | Single job; trivially unit-testable |
| **2. Molecules** | Single-capability units composing atoms (e.g., sparse image reader, thermal hysteresis step) | Composite controls (preference row, validated field) | Encapsulate one hidden invariant or interaction |
| **3. Organisms / Orchestrators** | Workflow coordinators exposing a **deep module** surface (e.g., OTA signer, sideload verifier) | Feature sections / preference screens | Coordinate molecules; inject I/O/deps at seams |

## Splitting Without Fragmentation (Harmony With Software Design Philosophy)

Avoid splitting files mechanically by line count or execution phase ("part1 / part2"), which breeds shallow pass-through wrappers ("classitis") and information leakage.

- **Split on ownership seams**: extract a module when it hides a distinct data layout, protocol, hardware/OS contract, or independent reason to change.
- **Keep coupled state cohesive**: functions sharing an internal lock or invariant belong together until a clean boundary exists.
- **Prefer composition & DI**: compose behaviors and pass dependencies explicitly so layers stay testable through their public seams.
- **Visual UI check**: for UI atoms/molecules/screens, visually inspect the rendered output (screenshot/preview) in addition to code review so spacing, clipping, and alignment issues are caught early.

## Verification Before Finishing

- Check `wc -l` on touched business files (`<= 500` lines, or net reduction on legacy >500-line files).
- Confirm downward-only imports (no circular dependencies) and verify extracted modules pass the deletion test from `software-design-philosophy`.
