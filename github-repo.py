#!/usr/bin/env python3
"""
prepare_github_repo.py — Stage a clean GitHub-ready copy of Veyra Forge.

Copies all GitHub-relevant source files, configs, scripts, tests, and curated
20-case test results from the Veyra Forge root directory into `<root>/github/`
without modifying any existing project files.

Usage (from the Veyra-Forge root directory):
    python prepare_github_repo.py
    python prepare_github_repo.py --clean
    python prepare_github_repo.py --docs-zip path/to/veyra_forge_github_docs.zip
    python prepare_github_repo.py --dry-run
"""

from __future__ import annotations

import argparse
import fnmatch
import shutil
import sys
import zipfile
from pathlib import Path

# Top-level directories to exclude completely
EXCLUDED_ROOT_DIRS = {
    ".git",
    ".venv",
    "venv",
    "env",
    "github",
    "checkpoints",
    "journals",
    "logs",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".vscode",
    ".idea",
}

# Directory names to skip anywhere in the tree
EXCLUDED_ANYWHERE_DIRS = {
    "__pycache__",
    "node_modules",
    ".venv",
    ".git",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".vite",
    "dist",
    "coverage",
    "htmlcov",
}

# Root-level files to exclude from the GitHub copy
EXCLUDED_ROOT_FILES = {
    ".env",
    ".env.local",
    "tree.txt",
    "prepare_github_repo.py",
    "veyra_forge_github_docs.zip",
}

# File patterns to skip anywhere in the tree
EXCLUDED_FILE_PATTERNS = {
    "*.pyc",
    "*.pyo",
    "*.pyd",
    "*.fhr",
    "*.jsonl",
    "*.log",
    ".DS_Store",
    "Thumbs.db",
    "desktop.ini",
    "*.swp",
    "*.swo",
}

# Required placeholder directories inside github/
REQUIRED_DATA_SUBDIRS = ("archives", "checkpoints", "journals", "logs")
REQUIRED_DOCS_PATHS = (
    "docs",
    "images",
    "test_results",
)

FALLBACK_GITIGNORE = """# Python virtual environments & caches
.venv/
venv/
__pycache__/
*.py[cod]
.pytest_cache/

# Frontend dependencies & build outputs
frontend/node_modules/
frontend/dist/
frontend/.vite/

# Secrets & local files
.env
.env.local
tree.txt
github/
documented_test_results_*/

# Runtime simulation artifacts
checkpoints/
journals/
logs/
data/archives/*
!data/archives/.gitkeep
data/checkpoints/*
!data/checkpoints/.gitkeep
data/journals/*
!data/journals/.gitkeep
data/logs/*
!data/logs/.gitkeep
*.fhr
*.jsonl
*.log

# OS & IDE
.DS_Store
Thumbs.db
.vscode/
.idea/
"""

REQUIRED_SCREENSHOTS = [
    ("dashboard.png", "Embedded in README.md — Main Dashboard view"),
    ("topology.png", "Embedded in README.md — Electrical Topology Graph"),
    ("grafana_telemetry.png", "Embedded in README.md — Grafana live telemetry dashboard"),
    ("appliances.png", "Optional (docs/ui_guide.md) — Appliances & plugin control"),
    ("faults.png", "Optional (docs/ui_guide.md) — Fault injection & alerts"),
    ("terminal.png", "Optional (docs/ui_guide.md) — Web Terminal / Diagnostics"),
]


def is_excluded_file(filename: str) -> bool:
    return any(fnmatch.fnmatch(filename, pat) for pat in EXCLUDED_FILE_PATTERNS)


def find_latest_test_results_dir(root: Path) -> Path | None:
    candidates = [
        p for p in root.iterdir()
        if p.is_dir() and p.name.startswith("documented_test_results_")
    ]
    if not candidates:
        return None
    # Sort lexicographically descending (timestamps YYYYMMDD_HHMMSS sort chronologically)
    candidates.sort(key=lambda p: p.name, reverse=True)
    return candidates[0]


def copy_project_tree(root: Path, dest: Path, dry_run: bool = False) -> tuple[int, int]:
    """Copy clean project tree from root into dest. Returns (files_copied, dirs_skipped)."""
    files_copied = 0
    dirs_skipped = 0

    for item in sorted(root.iterdir()):
        name = item.name

        # Skip raw timestamped test result folders here (handled separately into test_results/)
        if item.is_dir() and name.startswith("documented_test_results_"):
            dirs_skipped += 1
            continue

        if item.is_dir():
            if name in EXCLUDED_ROOT_DIRS or name in EXCLUDED_ANYWHERE_DIRS:
                dirs_skipped += 1
                continue

            # Walk subdirectory cleanly
            for sub_path in sorted(item.rglob("*")):
                rel = sub_path.relative_to(root)
                # Check if any parent directory is excluded
                if any(part in EXCLUDED_ANYWHERE_DIRS for part in rel.parts):
                    continue

                if sub_path.is_dir():
                    if not dry_run:
                        (dest / rel).mkdir(parents=True, exist_ok=True)
                    continue

                # Skip runtime files inside data/ except .gitkeep
                if rel.parts[0] == "data" and sub_path.name != ".gitkeep":
                    continue

                if is_excluded_file(sub_path.name):
                    continue

                target = dest / rel
                if not dry_run:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(sub_path, target)
                files_copied += 1

        elif item.is_file():
            if name in EXCLUDED_ROOT_FILES or is_excluded_file(name):
                continue
            if not dry_run:
                dest.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, dest / name)
            files_copied += 1

    return files_copied, dirs_skipped


def ensure_scaffold_dirs(dest: Path, dry_run: bool = False) -> None:
    """Automatically create docs/, images/, test_results/, and data/*/.gitkeep."""
    for rel_dir in REQUIRED_DOCS_PATHS:
        if not dry_run:
            (dest / rel_dir).mkdir(parents=True, exist_ok=True)

    for sub in REQUIRED_DATA_SUBDIRS:
        gitkeep = dest / "data" / sub / ".gitkeep"
        if not dry_run:
            gitkeep.parent.mkdir(parents=True, exist_ok=True)
            if not gitkeep.exists():
                gitkeep.write_text("", encoding="utf-8")


def copy_test_results(root: Path, dest: Path, dry_run: bool = False) -> tuple[str | None, int]:
    """Copy newest documented_test_results_* folder contents into dest/test_results/."""
    latest = find_latest_test_results_dir(root)
    if latest is None:
        return None, 0

    target_dir = dest / "test_results"
    count = 0
    for item in sorted(latest.iterdir()):
        if item.is_file() and not is_excluded_file(item.name):
            if not dry_run:
                target_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, target_dir / item.name)
            count += 1
    return latest.name, count


def overlay_docs_pack(docs_zip: Path | None, dest: Path, dry_run: bool = False) -> list[str]:
    """Extract veyra_forge_github_docs.zip into dest/, creating docs/ & images/ paths automatically."""
    extracted: list[str] = []
    if docs_zip and docs_zip.is_file():
        with zipfile.ZipFile(docs_zip, "r") as zf:
            for member in zf.infolist():
                if member.is_dir():
                    continue
                rel = Path(member.filename)
                # Guard against zip-slip paths
                if rel.is_absolute() or ".." in rel.parts:
                    continue
                target = dest / rel
                if not dry_run:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(member, "r") as src, target.open("wb") as out:
                        shutil.copyfileobj(src, out)
                extracted.append(rel.as_posix())
    else:
        # Ensure .gitignore exists even if zip was not provided
        gitignore_path = dest / ".gitignore"
        if not dry_run and not gitignore_path.exists():
            gitignore_path.write_text(FALLBACK_GITIGNORE, encoding="utf-8", newline="\n")
            extracted.append(".gitignore (fallback)")
    return extracted


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Stage a clean GitHub-ready Veyra Forge repository into <root>/github/."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path.cwd(),
        help="Path to the Veyra Forge root directory (default: current directory).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output staging directory (default: <root>/github).",
    )
    parser.add_argument(
        "--docs-zip",
        type=Path,
        default=None,
        help="Path to veyra_forge_github_docs.zip (auto-detected in <root> if omitted).",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Remove existing github/ directory before staging.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview actions without writing files.",
    )
    args = parser.parse_args()

    root = args.root.resolve()
    dest = (args.output or (root / "github")).resolve()

    if not root.is_dir():
        print(f"[ERROR] Root directory not found: {root}", file=sys.stderr)
        return 1

    docs_zip = args.docs_zip.resolve() if args.docs_zip else (root / "veyra_forge_github_docs.zip")
    if not docs_zip.is_file():
        docs_zip = None

    if dest.exists() and args.clean:
        print(f"[CLEAN] Removing existing directory: {dest}")
        if not args.dry_run:
            shutil.rmtree(dest)

    mode = "DRY-RUN" if args.dry_run else "STAGING"
    print(f"[{mode}] Source : {root}")
    print(f"[{mode}] Target : {dest}")

    files_copied, dirs_skipped = copy_project_tree(root, dest, dry_run=args.dry_run)
    ensure_scaffold_dirs(dest, dry_run=args.dry_run)
    test_src, test_count = copy_test_results(root, dest, dry_run=args.dry_run)
    docs_files = overlay_docs_pack(docs_zip, dest, dry_run=args.dry_run)

    print("\n--- Summary ---")
    print(f"Project files copied : {files_copied}")
    print(f"Excluded root dirs   : {dirs_skipped}")
    if test_src:
        print(f"Test results copied  : {test_count} files from {test_src} -> github/test_results/")
    else:
        print("Test results copied  : 0 (no documented_test_results_* folder found in root)")

    if docs_zip:
        print(f"Docs pack unpacked   : {len(docs_files)} files from {docs_zip.name}")
        for f in docs_files:
            print(f"  + {f}")
    else:
        print("Docs pack unpacked   : none (place veyra_forge_github_docs.zip in root to auto-overlay)")

    print("\n--- Screenshots to Add Manually into github/images/ ---")
    for fname, desc in REQUIRED_SCREENSHOTS:
        print(f"  - images/{fname:22s} ({desc})")

    print("\n--- Next Steps to Push to GitHub ---")
    print(f'  cd "{dest}"')
    print("  git init -b main")
    print("  git add .")
    print('  git commit -m "Initial commit: Veyra Forge platform, docs, and 20-case verification"')
    print("  git remote add origin https://github.com/<your-username>/veyra-forge.git")
    print("  git push -u origin main")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())