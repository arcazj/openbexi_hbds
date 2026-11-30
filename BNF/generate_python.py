"""Regenerate the distributable Python parser from the canonical combined grammar."""

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("jar", type=Path, help="antlr-4.13.2-complete.jar")
    cli.add_argument("--java", default="java")
    args = cli.parse_args()
    grammar = Path(__file__).resolve().with_name("HBDSQuery.g4")
    target = grammar.parents[1] / "hbdservlet" / "generated"
    with tempfile.TemporaryDirectory() as scratch:
        subprocess.run(
            [
                args.java,
                "-jar",
                str(args.jar.resolve()),
                "-Dlanguage=Python3",
                "-visitor",
                "-no-listener",
                "-Xexact-output-dir",
                "-o",
                scratch,
                grammar.name,
            ],
            cwd=grammar.parent,
            check=True,
        )
        target.mkdir(parents=True, exist_ok=True)
        for name in ("HBDSQueryLexer.py", "HBDSQueryParser.py", "HBDSQueryVisitor.py"):
            source = Path(scratch, name)
            if "by ANTLR 4.13.2" not in source.read_text(encoding="utf-8").splitlines()[0]:
                raise SystemExit("Use the ANTLR 4.13.2 generator")
            shutil.copyfile(source, target / name)


if __name__ == "__main__":
    main()
