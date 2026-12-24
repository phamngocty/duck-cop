#!/usr/bin/env bash
set -euo pipefail

# Harness Engineering Hard Gate (Trust Pyramid)
# Blocks suppression comments, workarounds, and runs strict stack checks.

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

echo "=== [1/3] Scanning for forbidden suppression comments & workarounds ==="

FORBIDDEN_PATTERN='(@ts-ignore|@ts-nocheck|@ts-expect-error|eslint-disable|#\s*type:\s*ignore|#\s*noqa|#\s*pylint:\s*disable|//\s*nolint|#\[allow\(|HACK:|WORKAROUND:)'

SCAN_FILES=()
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  while IFS= read -r f; do
    [[ -n "$f" && -f "$f" ]] && SCAN_FILES+=("$f")
  done < <(git diff --name-only --diff-filter=ACMRTUXB HEAD 2>/dev/null || true)

  while IFS= read -r f; do
    [[ -n "$f" && -f "$f" ]] && SCAN_FILES+=("$f")
  done < <(git ls-files --others --exclude-standard 2>/dev/null || true)
fi

if [[ ${#SCAN_FILES[@]} -eq 0 ]]; then
  while IFS= read -r f; do
    [[ -n "$f" ]] && SCAN_FILES+=("$f")
  done < <(find . -maxdepth 5 -type f \
    ! -path './.git/*' \
    ! -path './.agent/*' \
    ! -path './node_modules/*' \
    ! -path './.venv/*' \
    ! -path './venv/*' \
    ! -path './.pio/*' \
    ! -path './dist/*' \
    ! -path './build/*' \
    ! -path './target/*' \
    2>/dev/null || true)
fi

FILTERED_FILES=()
for f in "${SCAN_FILES[@]}"; do
  case "$f" in
    .agent/*|./.agent/*|node_modules/*|./node_modules/*|.git/*|./.git/*|*.png|*.jpg|*.jpeg|*.gif|*.ico|*.exe|*.bin|*.lock|AGENTS.md|./AGENTS.md)
      continue
      ;;
  esac
  if [[ -f "$f" ]]; then
    FILTERED_FILES+=("$f")
  fi
done

if [[ ${#FILTERED_FILES[@]} -gt 0 ]]; then
  if grep -nE "$FORBIDDEN_PATTERN" "${FILTERED_FILES[@]}"; then
    echo "FAIL: Forbidden suppression comment or HACK:/WORKAROUND: detected!"
    exit 1
  else
    echo "PASS: Scanned ${#FILTERED_FILES[@]} file(s) — 0 suppressions or workarounds found."
  fi
else
  echo "PASS: No project source files to scan yet (workspace contains harness scaffolding only)."
fi

echo ""
echo "=== [2/3] Auto-detecting language/framework & running strict checks ==="

STACK_DETECTED=0

# TypeScript / JavaScript
if [[ -f "package.json" || -f "tsconfig.json" ]]; then
  STACK_DETECTED=1
  echo "[Stack] Node.js / TypeScript detected"
  if [[ -f "tsconfig.json" ]]; then
    echo "-> Running strict TypeScript typecheck..."
    npx --no-install tsc --noEmit --strict || npx tsc --noEmit --strict
  fi
  if [[ -f "package.json" ]] && grep -q '"lint"' package.json; then
    echo "-> Running npm run lint..."
    npm run lint
  fi
  if [[ -f "package.json" ]] && grep -q '"test"' package.json; then
    echo "-> Running npm test..."
    npm test
  fi
fi

# Python
PY_FILES="$(find . -maxdepth 4 -name '*.py' ! -path './.agent/*' ! -path './.venv/*' ! -path './venv/*' 2>/dev/null | head -n 1 || true)"
if [[ -f "pyproject.toml" || -f "requirements.txt" || -n "$PY_FILES" ]]; then
  STACK_DETECTED=1
  echo "[Stack] Python detected"
  if command -v ruff >/dev/null 2>&1; then
    echo "-> Running ruff check..."
    ruff check .
  fi
  if command -v mypy >/dev/null 2>&1; then
    echo "-> Running mypy --strict..."
    mypy --strict .
  fi
  if command -v pytest >/dev/null 2>&1; then
    echo "-> Running pytest..."
    if find . -maxdepth 5 \( -name 'test_*.py' -o -name '*_test.py' \) ! -path './.agent/*' ! -path './.venv/*' | grep -q .; then
      pytest
    else
      echo "INFO: No pytest files found, skipping."
    fi
  fi
fi

# Go
if [[ -f "go.mod" ]]; then
  STACK_DETECTED=1
  echo "[Stack] Go detected"
  go vet ./...
  if command -v golangci-lint >/dev/null 2>&1; then
    golangci-lint run
  fi
  go test ./...
fi

# Rust
if [[ -f "Cargo.toml" ]]; then
  STACK_DETECTED=1
  echo "[Stack] Rust detected"
  cargo clippy --all-targets -- -D warnings
  cargo test
fi

# PlatformIO / C++
if [[ -f "platformio.ini" ]]; then
  STACK_DETECTED=1
  echo "[Stack] PlatformIO C/C++ detected"
  PIO_CMD=""
  if command -v pio >/dev/null 2>&1; then
    PIO_CMD="pio"
  elif [[ -x "$HOME/.platformio/penv/Scripts/pio.exe" ]]; then
    PIO_CMD="$HOME/.platformio/penv/Scripts/pio.exe"
  elif [[ -x "$HOME/.platformio/penv/bin/pio" ]]; then
    PIO_CMD="$HOME/.platformio/penv/bin/pio"
  fi
  if [[ -n "$PIO_CMD" ]]; then
    "$PIO_CMD" run
  else
    echo "WARN: 'pio' CLI not found in PATH or ~/.platformio/penv."
  fi
fi

if [[ "$STACK_DETECTED" -eq 0 ]]; then
  echo "INFO: No language/framework project files detected yet (no package.json, pyproject.toml, go.mod, Cargo.toml, platformio.ini)."
fi

echo ""
echo "=== [3/3] Harness verification complete ==="
echo "ALL HARNESS CHECKS PASSED."
