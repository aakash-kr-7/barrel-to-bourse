"""Build the dashboard and run every QA command in specification order."""

from __future__ import annotations

import subprocess
import sys

from qa_common import arguments, report

from crn import paths


def main() -> int:
    """Continue after individual failures and return a combined status."""
    args = arguments(__doc__ or "Dashboard QA", figures=True).parse_args()
    fixture = ["--fixture"] if args.fixture else []
    opts = ["--html", str(args.html), "--out", str(args.out), *fixture]
    scripts = paths.DASHBOARD_DIR / "scripts"
    commands = [
        ("build", ["uv", "run", "crn", "dashboard", "build", *fixture]),
        ("parity", ["uv", "run", "crn", "verify", "parity", *opts]),
        *[
            (name, [sys.executable, str(scripts / f"{name}.py"), *opts])
            for name in ("torture", "a11y", "domtext", "offline")
        ],
        (
            "screens",
            [sys.executable, str(scripts / "screens.py"), *opts, "--figures", str(args.figures)],
        ),
    ]
    counts: dict[str, int] = {}
    for name, command in commands:
        counts[name] = subprocess.run(command, cwd=paths.ROOT, check=False).returncode
    print("\nDashboard QA")
    print(f"{'Gate':<16} Result")
    for name, code in counts.items():
        print(f"{name:<16} {'PASS' if code == 0 else f'FAIL ({code})'}")
    return report(
        args.out,
        "qa_all",
        {"ok": not any(counts.values()), "exit_codes": counts},
        f"{sum(code == 0 for code in counts.values())}/{len(counts)} gates passed",
    )


if __name__ == "__main__":
    raise SystemExit(main())
