# Contributing to `jsondrift`

Thank you for your interest in contributing to `jsondrift`!

## Core Principles

1. **Zero runtime dependencies** in both Python and TypeScript production code.
2. **Spec-first & 100% cross-language parity:** any behavioral change or bug fix must add or update a shared JSON fixture in [`fixtures/`](./fixtures) and pass `pytest`, `vitest`, and `scripts/check_parity.py`.

## Local Development

### Python
```bash
cd packages/python
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -v
```

### TypeScript
```bash
cd packages/typescript
npm install
npm run typecheck
npm test
npm run build
```

### Cross-Language Parity
```bash
packages/python/.venv/bin/python scripts/check_parity.py
```

## Pull Request Checklist

- [ ] Updated `SPEC.md` and shared fixtures in `fixtures/` (if changing behavior)
- [ ] All Python tests (`pytest`) pass
- [ ] All TypeScript tests (`vitest`), typecheck (`tsc --noEmit`), and build (`tsup`) pass
- [ ] `scripts/check_parity.py` passes byte-for-byte
- [ ] Zero runtime dependencies added
