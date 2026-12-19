---
name: code-standards-review
description: >-
  Perform a structured, review-first audit of git diffs, patches, or modules across
  two independent axes: (1) Correctness & Spec Alignment and (2) Coding Standards
  (Software Design Philosophy, Atomic Design <= 500-line business file budget, and
  OS/systems safety). Use when reviewing changes, PRs, patches, or auditing code quality.
metadata:
  category: coding-standards
  adapted_from: >-
    skills.sh: mattpocock/skills (code-review),
    sanyuan0704/sanyuan-skills (code-review-expert)
---

# Code Standards & Diff Review

Default to **review-only** output (report findings without modifying files) unless the user asks you to fix issues directly. Evaluate changes along two separate axes so strong code style never masks a wrong requirement, and passing behavior never masks structural decay.

## Scope & Preflight

1. Identify the review boundary (`git status -sb`, `git diff --stat`, commit range, or target patch/files). If the diff is empty, inspect staged changes or ask what range to review.
2. Check repository rules (`AGENTS.md`) and any originating spec/doc/issue first—documented repo conventions override generic heuristics.
3. Run a fast line-count check (`wc -l`) on every added or modified business/logic source file.

## Axis 1 — Correctness & Spec Alignment

- **Functional gaps & scope creep**: requirements missing, partially implemented, or unrequested behavioral changes slipped into the diff.
- **Edge cases & boundaries**: empty/malformed inputs, integer overflow/truncation, off-by-one, error/rollback paths, idempotency on retry.
- **Test & verification coverage**: whether changed behavior and failure modes have matching host/unit tests, and whether claims match actual observed checks.

## Axis 2 — Design, Atomic Modularity & Systems Safety

- **Software Design Philosophy** (`.agents/skills/software-design-philosophy/SKILL.md`):
  - Shallow modules / pass-through methods, information leakage, temporal decomposition, unnecessary config knobs, missing invariant/"why" comments, vague names.
- **Atomic Design & `<= 500`-Line Gate** (`.agents/skills/atomic-design-principles/SKILL.md`):
  - Any new or refactored business/logic file exceeding **500 lines** (or a legacy >500-line file grown larger without splitting along a clean seam).
  - Circular dependencies, mixed abstraction layers, or mechanical over-splitting that creates trivial pass-through files.
- **Systems / Mobile OS Security & Reliability**:
  - Fail-closed violations (swallowed errors, broad `except`, silent fallback on integrity/security/partition checks).
  - Concurrency & lifecycle bugs (TOCTOU races, missing locks, cleanup leaks on error unwind, symlink attacks on privileged/key/state paths).
  - Platform regressions (ABI/uapi breakage, SELinux `neverallow` or over-broad `allow`, unsafe device mutations, `git diff --check` whitespace errors in patches).

Skip trivial formatting issues already enforced by linters or build checks; distinguish hard rule violations from judgment-call smells.

## Output Structure

Keep findings crisp, concrete, and ordered by severity (`Blocker` -> `High` -> `Medium` -> `Low`):

1. **Verdict & Scope**: files/lines reviewed, `<= 500`-line check status, and separate pass/attention status for **Axis 1 (Correctness/Spec)** and **Axis 2 (Standards/Design)**.
2. **Findings** (grouped by axis or severity): each item cites `file:line`, concrete impact, and a minimal safe fix.
3. **Unchecked / Residual Risk**: explicitly note what could not be verified locally (e.g., WSL2 full AOSP compile, on-device runtime behavior).
