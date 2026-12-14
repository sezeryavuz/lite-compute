"""Check the five versioned guides and their representative offline handoffs."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import subprocess
import sys
from pathlib import Path

import yaml


def read(path):
    return yaml.safe_load(Path(path).read_text())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exercise", metavar="EXE", type=Path)
    args = parser.parse_args()
    citation = read("CITATION.cff")
    assert citation["title"] == "LiteCompute" and citation["cff-version"] == "1.2.0"
    assert citation["authors"] == [{"name": "sezeryavuz"}]
    forms = Path(".github/ISSUE_TEMPLATE")
    assert read(forms / "config.yml") == {"blank_issues_enabled": False}
    for form in ("science", "bug"):
        data = read(forms / (form + ".yml"))
        assert data["title"].strip() == f"[{form}]"
        ids = [x["id"] for x in data["body"] if "id" in x]
        assert len(ids) == len(set(ids)) and "rights" in ids
        assert data["body"][-1]["attributes"]["options"][0]["required"] is True
    assert "Confidential reporting is not configured" in Path("SECURITY.md").read_text()
    guides = {
        "implementation": ("formats.py", "transform.py"),
        "science": ("motion.py",),
        "security": ("providers.py", "consumer.py"),
        "triage": ("events.py",),
        "release": ("recovery.py",),
    }
    for name, tests in guides.items():
        doc = Path("docs/maintenance", name + ".md").read_text()
        assert doc.splitlines()[0].endswith(" · v1")
        for field in ("Inputs", "Writes", "Stop", "Handoff"):
            assert "**" + field + "**" in doc
        for test in tests:
            path = Path("tests/maintenance" if name == "triage" else "tests/contract", test)
            assert path.is_file() and test in doc
            if args.exercise:
                # No commands are derived from Markdown or event payloads.
                subprocess.run(
                    [sys.executable, "-B", str(path), str(args.exercise.resolve())],
                    timeout=300,
                    check=True,
                )
        print(name, "synthetic checks passed" if args.exercise else "structure verified")


if __name__ == "__main__":
    main()
