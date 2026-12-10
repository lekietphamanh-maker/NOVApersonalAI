"""NOSA's code map: which of Nova's modules import which, what each defines, and review slices of related files that
fit one Reviewer run. Built locally with Python's own parser (and a plain scan for the HUD's JavaScript imports): no
model, no network, the same answer every time.

The idea of a local code graph cut into slices that know what calls what comes from Graphify (Apache-2.0,
Graphify-Labs/graphify). Nova is flat Python plus a little JavaScript, so this stdlib version replaces Graphify's
tree-sitter build and its ~15 grammar packages. The code is Nova's own."""
from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

SKIPPED = ("tests", "vendor", "node_modules", "packaging", "migrations", "__pycache__", ".git", ".claude",
           "build", "dist", "harvest")
SLICE_LINES = 2500
_JS_IMPORT = re.compile(r"""(?:import\s[^'"]*?from\s*|import\s*\(\s*|import\s+)['"](\.{1,2}/[^'"]+)['"]""")


@dataclass
class Module:
    path: str  # relative, with forward slashes
    lines: int
    defines: list[str] = field(default_factory=list)
    imports: set[str] = field(default_factory=set)  # other mapped modules, by path


@dataclass
class CodeMap:
    modules: dict[str, Module]

    def imported_by(self, path: str) -> list[str]:
        return sorted(name for name, module in self.modules.items() if path in module.imports)

    def neighbours(self, path: str) -> set[str]:
        return set(self.modules[path].imports) | set(self.imported_by(path))

    def slices(self, budget: int = SLICE_LINES) -> list[list[str]]:
        """Every module in exactly one slice. A slice starts at the biggest module not yet placed and takes its
        closest neighbours (most shared links first) while the slice stays under `budget` lines."""
        placed: set[str] = set()
        result: list[list[str]] = []
        for seed in sorted(self.modules, key=lambda name: (-self.modules[name].lines, name)):
            if seed in placed:
                continue
            group, size = [seed], self.modules[seed].lines
            placed.add(seed)
            candidates = sorted(self.neighbours(seed) - placed,
                                key=lambda name: (-len(self.neighbours(name) & set(group)), self.modules[name].lines, name))
            for name in candidates:
                if size + self.modules[name].lines <= budget:
                    group.append(name)
                    placed.add(name)
                    size += self.modules[name].lines
            result.append(group)
        return result

    def to_json(self) -> str:
        return json.dumps({name: {"lines": module.lines, "defines": module.defines,
                                  "imports": sorted(module.imports), "imported_by": self.imported_by(name)}
                           for name, module in sorted(self.modules.items())}, indent=1)


def _python(path: Path, relative: str, by_name: dict[str, str]) -> Module:
    source = path.read_text(encoding="utf-8", errors="replace")
    module = Module(relative, source.count("\n") + 1)
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return module
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            module.defines.append(node.name)
    for node in ast.walk(tree):
        names = ([alias.name for alias in node.names] if isinstance(node, ast.Import)
                 else [node.module or ""] if isinstance(node, ast.ImportFrom) and node.level == 0 else [])
        if isinstance(node, ast.ImportFrom) and node.level == 0:
            names += [f"{node.module}.{alias.name}" for alias in node.names]  # from pkg import submodule
        for name in names:
            target = by_name.get(name)
            if target and target != relative:
                module.imports.add(target)
    return module


def _javascript(path: Path, relative: str, known: set[str]) -> Module:
    source = path.read_text(encoding="utf-8", errors="replace")
    module = Module(relative, source.count("\n") + 1,
                    defines=re.findall(r"^(?:export\s+)?(?:async\s+)?function\s+(\w+)", source, re.MULTILINE))
    for spec in _JS_IMPORT.findall(source):
        target = (path.parent / spec).resolve()
        for candidate in (target, target.with_suffix(".js")):
            name = candidate.as_posix()
            if name in known:
                module.imports.add(name)
    return module


def build(repo: Path) -> CodeMap:
    repo = repo.resolve()
    files = [path for path in sorted(repo.rglob("*")) if path.suffix in (".py", ".js", ".mjs") and path.is_file()
             and not any(part in SKIPPED for part in path.relative_to(repo).parts[:-1])
             and not path.name.endswith(".test.mjs")]
    relative = {path: path.relative_to(repo).as_posix() for path in files}
    by_name = {rel[:-3].replace("/", ".").removesuffix(".__init__"): rel for rel in relative.values() if rel.endswith(".py")}
    absolute_js = {path.resolve().as_posix(): rel for path, rel in relative.items() if path.suffix != ".py"}
    modules: dict[str, Module] = {}
    for path, rel in relative.items():
        if path.suffix == ".py":
            modules[rel] = _python(path, rel, by_name)
        else:
            module = _javascript(path, rel, set(absolute_js))
            module.imports = {absolute_js[name] for name in module.imports}
            modules[rel] = module
    return CodeMap(modules)


def main() -> int:  # pragma: no cover - `python nosa_codemap.py <repo> [out.json]`
    import sys
    repo = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    code_map = build(repo)
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(code_map.to_json(), encoding="utf-8")
    for number, group in enumerate(code_map.slices(), 1):
        print(f"slice {number}: {sum(code_map.modules[name].lines for name in group)} lines: {', '.join(group)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
