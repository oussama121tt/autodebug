"""Extraction des symboles Python (fonctions, méthodes, classes) avec tree-sitter."""

from __future__ import annotations

import ast
import hashlib
import re
import warnings
from dataclasses import asdict, dataclass
from pathlib import PurePosixPath
from typing import Any

import tree_sitter_python as tspython
from tree_sitter import Language, Node, Parser

_PARSER = Parser(Language(tspython.language()))
_TEST_DIRS = {"tests", "test", "testing"}


@dataclass(frozen=True)
class Symbol:
    id: str
    kind: str  # "function" | "method" | "class" | "module" (pseudo-symbole par fichier)
    file: str  # chemin POSIX relatif à la racine du dépôt
    start_line: int
    end_line: int
    signature: str
    docstring: str
    code: str
    content_hash: str
    parent: str | None
    calls: tuple[str, ...]
    is_test: bool

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["calls"] = list(self.calls)
        return data

    @staticmethod
    def from_dict(data: dict[str, Any]) -> Symbol:
        return Symbol(**{**data, "calls": tuple(data["calls"])})


def is_test_path(rel_path: str) -> bool:
    """Vrai pour un fichier de test (dossier tests/test/testing, test_*.py, *_test.py, conftest)."""
    p = PurePosixPath(rel_path)
    name = p.name
    if any(part in _TEST_DIRS for part in p.parts[:-1]):
        return True
    return name.startswith("test_") or name.endswith("_test.py") or name == "conftest.py"


def _text(node: Node, src: bytes) -> str:
    return src[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _signature(node: Node, body: Node | None, src: bytes) -> str:
    end = body.start_byte if body is not None else node.end_byte
    raw = src[node.start_byte : end].decode("utf-8", errors="replace")
    return re.sub(r"\s+", " ", raw).strip().rstrip(":").strip()


def _docstring(body: Node | None, src: bytes) -> str:
    if body is None or body.named_child_count == 0:
        return ""
    first = body.named_children[0]
    if first.type != "expression_statement" or first.named_child_count == 0:
        return ""
    literal = first.named_children[0]
    if literal.type != "string":
        return ""
    try:
        with (
            warnings.catch_warnings()
        ):  # échappements invalides dans les docstrings : bruit sans intérêt
            warnings.simplefilter("ignore", SyntaxWarning)
            value = ast.literal_eval(_text(literal, src))
    except (ValueError, SyntaxError):
        return ""
    return value.strip() if isinstance(value, str) else ""


def _calls(body: Node | None, src: bytes) -> tuple[str, ...]:
    names: set[str] = set()
    if body is None:
        return ()
    stack = [body]
    while stack:
        node = stack.pop()
        if node.type in ("function_definition", "class_definition"):
            continue  # une définition imbriquée a ses propres appels : ne pas les attribuer ici
        if node.type == "call":
            fn = node.child_by_field_name("function")
            if fn is not None and fn.type == "identifier":
                names.add(_text(fn, src))
            elif fn is not None and fn.type == "attribute":
                attr = fn.child_by_field_name("attribute")
                if attr is not None:
                    names.add(_text(attr, src))
        stack.extend(node.children)
    return tuple(sorted(names))


def _walk(
    node: Node,
    src: bytes,
    rel_path: str,
    parent_qual: str | None,
    in_class: bool,
    out: list[Symbol],
) -> None:
    for child in node.children:
        if child.type not in ("function_definition", "class_definition"):
            _walk(child, src, rel_path, parent_qual, in_class, out)
            continue
        name_node = child.child_by_field_name("name")
        if name_node is None:
            continue
        name = _text(name_node, src)
        qual = f"{parent_qual}.{name}" if parent_qual else name
        is_class = child.type == "class_definition"
        kind = "class" if is_class else ("method" if in_class else "function")
        body = child.child_by_field_name("body")
        code = _text(child, src)
        out.append(
            Symbol(
                id=f"{rel_path}::{qual}",
                kind=kind,
                file=rel_path,
                start_line=child.start_point[0] + 1,
                end_line=child.end_point[0] + 1,
                signature=_signature(child, body, src),
                docstring=_docstring(body, src),
                code=code,
                content_hash=hashlib.sha256(code.encode("utf-8")).hexdigest(),
                parent=parent_qual,
                calls=_calls(body, src),
                is_test=is_test_path(rel_path),
            )
        )
        if body is not None:
            _walk(body, src, rel_path, qual, is_class, out)


MAX_MODULE_CODE = 4000  # caractères : au-delà, le code de niveau module est tronqué
_DEF_TYPES = ("function_definition", "class_definition", "decorated_definition")


def _module_symbol(root: Node, src: bytes, rel_path: str, n_lines: int) -> Symbol:
    """Pseudo-symbole kind="module" : docstring + code de niveau module (imports, constantes...)."""
    parts: list[str] = []
    for child in root.children:
        if child.type in _DEF_TYPES:
            continue  # le contenu des définitions appartient à leurs propres symboles
        parts.append(_text(child, src))
    code = "\n".join(p for p in parts if p.strip())
    if len(code) > MAX_MODULE_CODE:
        code = code[:MAX_MODULE_CODE] + "\n# [tronqué]"
    return Symbol(
        id=f"{rel_path}::<module>",
        kind="module",
        file=rel_path,
        start_line=1,
        end_line=max(1, n_lines),
        signature=f"module {rel_path}",
        docstring=_docstring(root, src),
        code=code,
        content_hash=hashlib.sha256(code.encode("utf-8")).hexdigest(),
        parent=None,
        calls=_calls(root, src),
        is_test=is_test_path(rel_path),
    )


def parse_python_source(rel_path: str, source: bytes) -> list[Symbol]:
    """Renvoie les symboles d'un fichier Python, module compris. Tolère le code cassé."""
    tree = _PARSER.parse(source)
    out: list[Symbol] = []
    _walk(tree.root_node, source, rel_path, None, False, out)
    n_lines = source.count(b"\n") + 1
    out.append(_module_symbol(tree.root_node, source, rel_path, n_lines))
    return out
