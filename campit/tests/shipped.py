# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What CampIT ships, read from its files for the hygiene tests: JSON records and Python functions."""

import ast
import json
from collections.abc import Callable, Iterator
from functools import cache
from pathlib import Path

import frappe

APP_DIR = Path(frappe.get_app_path("campit"))
# Built, served or test files, none of which migrate imports as a record.
NOT_RECORDS = {"public", "www", "locale", "translations", "node_modules", "tests"}


@cache
def get_records() -> tuple[tuple[str, dict], ...]:
	"""(path, record) for each record that migrate imports, fixtures included."""
	records = []
	for path in sorted(APP_DIR.rglob("*.json")):
		relative = path.relative_to(APP_DIR)
		if NOT_RECORDS & set(relative.parts) or path.name.startswith("test_"):
			continue
		data = json.loads(path.read_text())
		for record in data if isinstance(data, list) else [data]:
			if isinstance(record, dict) and "doctype" in record:
				records.append((str(relative), record))
	return tuple(records)


def get_shipped(doctype: str) -> list[dict]:
	return [record for _path, record in get_records() if record["doctype"] == doctype]


def get_doctypes() -> dict[str, dict]:
	return {record["name"]: record for record in get_shipped("DocType")}


def get_list_script(doctype: str) -> str:
	folder = frappe.scrub(doctype)
	return "".join(path.read_text() for path in APP_DIR.glob(f"*/doctype/{folder}/{folder}_list.js"))


def get_call_name(node: ast.AST) -> str:
	"""The last part of what *node* calls or names: "save" for `doc.save()`."""
	node = node.func if isinstance(node, ast.Call) else node
	return node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", "")


def get_keyword(call: ast.Call, name: str) -> ast.expr | None:
	return next((item.value for item in call.keywords if item.arg == name), None)


def get_decorator(function: ast.FunctionDef, name: str) -> ast.expr | None:
	return next((node for node in function.decorator_list if get_call_name(node) == name), None)


class AppSource:
	"""Python modules by dotted name, and what their functions reach through calls into each other."""

	def __init__(self, sources: dict[str, str]):
		self.trees = {module: ast.parse(source) for module, source in sources.items()}
		self.functions = {
			(module, node.name): node
			for module, tree in self.trees.items()
			for node in tree.body
			if isinstance(node, ast.FunctionDef)
		}
		self.imports = {module: dict(self.read_imports(module)) for module in self.trees}

	def read_imports(self, module: str) -> Iterator[tuple[str, str]]:
		"""(local name, dotted target) for each `from` import, relative ones made absolute."""
		for node in ast.walk(self.trees[module]):
			if isinstance(node, ast.ImportFrom):
				package = module.split(".")[: -node.level] if node.level else []
				base = ".".join([*package, node.module or ""]).strip(".")
				for alias in node.names:
					yield alias.asname or alias.name, f"{base}.{alias.name}"

	def get_whitelisted(self) -> Iterator[tuple[str, str, ast.FunctionDef]]:
		"""(module, dotted name, function) for each whitelisted function and method."""
		for module, tree in self.trees.items():
			for node in tree.body:
				owner, members = (
					(f"{node.name}.", node.body) if isinstance(node, ast.ClassDef) else ("", [node])
				)
				for function in members:
					if isinstance(function, ast.FunctionDef) and get_decorator(function, "whitelist"):
						yield module, f"{module}.{owner}{function.name}", function

	def get_callee(self, module: str, call: ast.Call) -> tuple[str, str] | None:
		"""The (module, function) of this app that *call* runs, when its name says so."""
		imports = self.imports[module]
		if isinstance(call.func, ast.Name):
			target = imports.get(call.func.id, f"{module}.{call.func.id}")
		elif isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name):
			target = f"{imports.get(call.func.value.id)}.{call.func.attr}"
		else:
			return None
		key = tuple(target.rsplit(".", 1))
		return key if key in self.functions else None

	def reaches(
		self, module: str, function: ast.FunctionDef, matches: Callable[[ast.AST], bool], seen=frozenset()
	) -> bool:
		"""True when *matches* holds for a node of *function* or of an app function that it calls."""
		for node in (node for statement in function.body for node in ast.walk(statement)):
			if matches(node):
				return True
			callee = self.get_callee(module, node) if isinstance(node, ast.Call) else None
			if callee and callee not in seen:
				if self.reaches(callee[0], self.functions[callee], matches, seen | {callee}):
					return True
		return False


@cache
def get_app_source() -> AppSource:
	sources = {}
	for path in sorted(APP_DIR.rglob("*.py")):
		relative = path.relative_to(APP_DIR.parent).with_suffix("")
		if "tests" not in relative.parts and not path.name.startswith("test_"):
			# A package is named after its __init__.py, so that its imports resolve.
			sources[".".join(relative.parts).removesuffix(".__init__")] = path.read_text()
	return AppSource(sources)
