"""marginalia CLI entrypoint (docs/PLAN.md §5.5)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from marginalia.ingest.build import build_artifact

DEFAULT_ARTIFACT_ROOT = Path("data/artifact")


def _print_build_result(result) -> None:
    m = result.manifest
    print(f"Built artifact at {result.artifact_dir}")
    print(
        f"added={m.added_count} changed={m.changed_count} deleted={m.deleted_count} "
        f"merged={m.merged_count} rejected={m.rejected_count}"
    )
    if m.warnings:
        print(f"{len(m.warnings)} warning(s):")
        for w in m.warnings:
            print(f"  - {w}")


def _cmd_ingest(args: argparse.Namespace) -> int:
    output_root = Path(args.artifact_root)
    prior_dir = output_root / "current" if (output_root / "current").exists() else None
    result = build_artifact(
        corpus_path=Path(args.corpus), prior_artifact_dir=prior_dir, output_root=output_root
    )
    _print_build_result(result)
    return 0


def _cmd_sync(args: argparse.Namespace) -> int:
    output_root = Path(args.artifact_root)
    prior_dir = output_root / "current"
    if not prior_dir.exists():
        print(
            f"No existing artifact at {prior_dir}; nothing to sync against. Run 'ingest' first.",
            file=sys.stderr,
        )
        return 1
    result = build_artifact(
        corpus_path=Path(args.corpus), prior_artifact_dir=prior_dir, output_root=output_root
    )
    _print_build_result(result)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="marginalia")
    parser.add_argument(
        "--artifact-root", default=str(DEFAULT_ARTIFACT_ROOT), help="Artifact output root directory"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    ingest = subparsers.add_parser("ingest", help="Build a fresh or synced context artifact")
    ingest.add_argument("--corpus", required=True, help="Path to the Kindle export JSON")
    ingest.set_defaults(func=_cmd_ingest)

    sync = subparsers.add_parser("sync", help="Diff and promote against the existing artifact")
    sync.add_argument("--corpus", required=True, help="Path to the Kindle export JSON")
    sync.set_defaults(func=_cmd_sync)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
