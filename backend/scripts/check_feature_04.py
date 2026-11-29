#!/usr/bin/env python3
"""Quick validation script for feature 04 files (no imports, just syntax and structure checks)."""

import ast
import sys
from pathlib import Path

BACKEND = Path(__file__).parent.parent
FILES_TO_CHECK = [
    BACKEND / "app" / "services" / "transliteration.py",
    BACKEND / "app" / "services" / "customer_resolution.py",
    BACKEND / "app" / "nodes" / "resolve_customer.py",
    BACKEND / "app" / "models" / "customer.py",
    BACKEND / "app" / "graph" / "state.py",
    BACKEND / "app" / "graph" / "engine.py",
    BACKEND / "migrations" / "versions" / "0005_customer_aliases.py",
    BACKEND / "tests" / "test_transliteration.py",
    BACKEND / "tests" / "test_customer_resolution.py",
    BACKEND / "tests" / "test_resolve_stub.py",
]


def check_syntax(filepath: Path) -> tuple[bool, str]:
    """Check if the file has valid Python syntax."""
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            code = f.read()
        ast.parse(code)
        return True, "OK"
    except SyntaxError as e:
        return False, f"SyntaxError at line {e.lineno}: {e.msg}"
    except Exception as e:
        return False, f"Error: {e}"


def main() -> int:
    print("Feature 04 — Customer Resolution — Syntax Check")
    print("=" * 60)
    
    all_ok = True
    for filepath in FILES_TO_CHECK:
        if not filepath.exists():
            print(f"❌ {filepath.relative_to(BACKEND)}: File not found")
            all_ok = False
            continue
        
        ok, msg = check_syntax(filepath)
        status = "✓" if ok else "❌"
        print(f"{status} {filepath.relative_to(BACKEND)}: {msg}")
        if not ok:
            all_ok = False
    
    print("=" * 60)
    if all_ok:
        print("✓ All files have valid syntax")
        return 0
    else:
        print("❌ Some files have syntax errors")
        return 1


if __name__ == "__main__":
    sys.exit(main())
