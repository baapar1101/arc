"""Ensure API handlers that call i18n helpers actually import them.

Receipt/payment PDF used to import only negotiate_locale, then call
get_translator/apply_format. That raised NameError and the UI showed a
generic internet error.
"""
from __future__ import annotations

import ast
from pathlib import Path

_API_ROOT = Path(__file__).resolve().parents[1] / "adapters" / "api"
_I18N_NAMES = {"get_translator", "apply_format", "ARABIC_SCRIPT_LOCALES"}


def _module_i18n_imports(tree: ast.AST) -> set[str]:
	imported: set[str] = set()
	for node in getattr(tree, "body", []):
		if isinstance(node, ast.ImportFrom) and node.module == "app.core.i18n":
			imported.update(alias.name for alias in node.names)
	return imported


def _function_i18n_imports(func: ast.AST) -> set[str]:
	imported: set[str] = set()
	for node in ast.walk(func):
		if isinstance(node, ast.ImportFrom) and node.module == "app.core.i18n":
			imported.update(alias.name for alias in node.names)
	return imported


def _function_i18n_uses(func: ast.AST) -> set[str]:
	used: set[str] = set()
	for node in ast.walk(func):
		if isinstance(node, ast.Name) and node.id in _I18N_NAMES and isinstance(node.ctx, ast.Load):
			used.add(node.id)
	return used


def test_api_handlers_import_i18n_helpers_they_call():
	missing: list[str] = []
	for path in sorted(_API_ROOT.rglob("*.py")):
		tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
		module_imported = _module_i18n_imports(tree)
		for node in ast.walk(tree):
			if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
				continue
			unresolved = _function_i18n_uses(node) - _function_i18n_imports(node) - module_imported
			if unresolved:
				rel = path.relative_to(_API_ROOT.parents[1])
				missing.append(f"{rel}:{node.lineno} {node.name} missing {sorted(unresolved)}")
	assert missing == []
