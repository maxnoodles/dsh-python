"""Keep examples, local links, the CLI transcript and the source tree in sync."""

import ast
import doctest
import re
from pathlib import Path

import pytest

from practice.tests.case_course import run_module

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


@pytest.mark.parametrize("page", sorted(DOCS.glob("[0-9]*.md")), ids=lambda p: p.stem)
def test_lesson(page):
    result = doctest.testfile(str(page), module_relative=False, encoding="utf-8")
    assert result.attempted and not result.failed


def test_local_links():
    readme = ROOT / "README.md"
    for page in [readme, *DOCS.glob("*.md")]:
        for link in re.findall(r"\]\(([^)]+)\)", page.read_text()):
            if "://" not in link:
                target = (page.parent / link.split("#")[0]).resolve()
                assert target.is_relative_to(ROOT) and target.is_file(), (page, link)
    for chapter in DOCS.glob("[0-9]*.md"):
        assert chapter.name in readme.read_text()


def test_cli_snapshot():
    snapshot = ROOT / "tests" / "fixtures" / "echo.txt"
    assert run_module("practice").splitlines() == snapshot.read_text().splitlines()


def test_no_duplicate_functions():
    bodies: dict[str, str] = {}
    for path in ROOT.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if (
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and len(node.body) >= 5
            ):
                key = ast.dump(ast.Module(body=node.body, type_ignores=[]))
                location = f"{path.name}:{node.lineno}"
                assert key not in bodies, (location, bodies.get(key))
                bodies[key] = location
