"""Ensure allow-listed container sources follow the API module graph."""

import ast
from pathlib import Path


def test_api_modules_are_in_the_container_context():
    root = Path(__file__).resolve().parents[1]
    rules = (root / ".dockerignore").read_text().splitlines()
    copied = {
        name
        for line in (root / "Dockerfile").read_text().splitlines()
        if line.startswith("COPY ")
        for name in line.split()[1:-1]
    }
    todo = {"main", "schedule_reports"}
    seen = set()
    while todo:
        module = todo.pop()
        if module in seen:
            continue
        seen.add(module)
        source = root / (module + ".py")
        assert source.name in copied
        assert "!" + source.name in rules
        for node in ast.walk(ast.parse(source.read_bytes())):
            if isinstance(node, ast.Import):
                imports = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports = [node.module]
            else:
                continue
            todo.update(name for name in imports if (root / (name + ".py")).is_file())
