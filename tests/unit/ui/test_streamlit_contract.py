"""Static UI boundary checks that do not require a running Streamlit server."""

import ast
from pathlib import Path

UI_PATH = Path("src/aduan_my/ui/streamlit_app.py")


def test_ui_calls_facade_and_does_not_import_retrieval_or_model_adapters() -> None:
    source = UI_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported_modules = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    }

    assert "aduan_my.application.streamlit_facade" in imported_modules
    assert not any("qdrant" in module.casefold() for module in imported_modules)
    assert not any("gemini" in module.casefold() for module in imported_modules)
    assert "qdrant" not in source.casefold()
    assert "gemini" not in source.casefold()


def test_ui_exposes_the_eight_requested_screens_without_submission_control() -> None:
    source = UI_PATH.read_text(encoding="utf-8")

    for label in (
        "New synthetic case",
        "Evidence + timeline",
        "Missing-evidence pause",
        "Official guidance + citations",
        "Contradiction graph",
        "Draft + approval",
        "Download package",
        "Retrieval debug",
    ):
        assert label in source
    assert "Download synthetic manual-use package" in source
    assert "st.form_submit_button" not in source
    assert 'st.button("Submit' not in source
    assert 'st.button("Send' not in source
