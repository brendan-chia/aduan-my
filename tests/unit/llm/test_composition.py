"""Language-model composition tests that remain fully offline."""

from aduan_my.adapters.llm.fake import DeterministicFakeLanguageModel
from aduan_my.bootstrap import build_language_model
from aduan_my.config import load_config


def test_default_composition_uses_offline_fake_without_api_key() -> None:
    model = build_language_model(load_config({}))

    assert isinstance(model, DeterministicFakeLanguageModel)
