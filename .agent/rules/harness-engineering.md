---
trigger: always_on
description: Harness Engineering & Trust Pyramid mandatory guardrails (pstack / poteto-mode)
---

# Harness Engineering Rules

1. **Mandatory Skill Bootstrap**:
   - Read `.agent/skills/poteto-mode/SKILL.md` before starting any coding, debugging, or refactoring task.
   - On Antigravity, also follow `.agent/skills/poteto-mode/references/agy-tools.md`.

2. **Architecture & Subtraction First**:
   - Design module boundaries, interfaces, and data types (`architect` skill: `.agent/skills/architect/SKILL.md`) before writing implementation code.
   - Delete dead code, unused helpers, and obsolete branches (`principle-subtract-before-you-add` skill: `.agent/skills/principle-subtract-before-you-add/SKILL.md`) before adding new code.

3. **Zero-Tolerance for Suppressions & Workarounds**:
   - NEVER use `@ts-ignore`, `@ts-nocheck`, `@ts-expect-error`, `eslint-disable`, `# type: ignore`, `# noqa`, `# pylint: disable`, `// nolint`, `#[allow(...)]`, `HACK:`, or `WORKAROUND:`.
   - Fix root causes (`principle-fix-root-causes`) instead of silencing compiler/linter errors.

4. **Hard Verification Gate (Trust Pyramid)**:
   - Run `bash .agent/scripts/verify-harness.sh` before claiming any task is complete.
   - Report exact command output as proof. Never claim tests pass without running them after the final edit.
