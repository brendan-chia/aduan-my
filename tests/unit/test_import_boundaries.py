"""Small dependency-boundary regression checks without extra tooling."""

import ast
import sys
from pathlib import Path

ALLOWED_ROOTS = set(sys.stdlib_module_names) | {"aduan_my", "pydantic"}


def test_domain_imports_only_standard_library_pydantic_and_aduan_my() -> None:
    domain_root = Path("src/aduan_my/domain")
    for module_path in domain_root.glob("*.py"):
        tree = ast.parse(module_path.read_text(encoding="utf-8"), filename=str(module_path))
        imported_roots: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported_roots.update(alias.name.partition(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported_roots.add(node.module.partition(".")[0])
        assert imported_roots <= ALLOWED_ROOTS, module_path


def test_retrieval_services_do_not_import_concrete_adapters() -> None:
    for module_path in (
        Path("src/aduan_my/application/index_guidance.py"),
        Path("src/aduan_my/application/retrieve_guidance.py"),
    ):
        tree = ast.parse(module_path.read_text(encoding="utf-8"), filename=str(module_path))
        imported_modules = {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module is not None
        }
        assert not any(
            module.startswith("aduan_my.adapters")
            or module.startswith("fastembed")
            or module.startswith("qdrant_client")
            for module in imported_modules
        ), module_path


def test_google_sdk_is_confined_to_the_gemini_adapter() -> None:
    source_root = Path("src/aduan_my")
    allowed_module = Path("src/aduan_my/adapters/llm/gemini.py")
    for module_path in source_root.rglob("*.py"):
        if module_path == allowed_module:
            continue
        tree = ast.parse(module_path.read_text(encoding="utf-8"), filename=str(module_path))
        imported_modules = {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module is not None
        }
        imported_names = {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        }
        assert not any(name == "google" or name.startswith("google.") for name in imported_modules)
        assert not any(name == "google" or name.startswith("google.") for name in imported_names)


def test_langgraph_is_confined_to_workflow_and_checkpoint_infrastructure() -> None:
    source_root = Path("src/aduan_my")
    allowed_roots = (
        Path("src/aduan_my/workflow"),
        Path("src/aduan_my/adapters/checkpointing"),
    )
    for module_path in source_root.rglob("*.py"):
        if any(module_path.is_relative_to(root) for root in allowed_roots):
            continue
        tree = ast.parse(module_path.read_text(encoding="utf-8"), filename=str(module_path))
        imported_modules = {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module is not None
        }
        imported_names = {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        }
        assert not any(
            name == "langgraph" or name.startswith("langgraph.") for name in imported_modules
        )
        assert not any(
            name == "langgraph" or name.startswith("langgraph.") for name in imported_names
        )
