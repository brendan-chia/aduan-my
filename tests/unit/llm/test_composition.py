"""Language-model composition tests that remain fully offline."""

from aduan_my.adapters.llm.fake import DeterministicFakeLanguageModel
from aduan_my.adapters.llm.ollama import OllamaLanguageModel
from aduan_my.bootstrap import build_language_model
from aduan_my.config import load_config


def test_default_composition_uses_offline_fake_without_api_key() -> None:
    model = build_language_model(load_config({}))

    assert isinstance(model, DeterministicFakeLanguageModel)


def test_ollama_composition_uses_configured_local_adapter() -> None:
    model = build_language_model(
        load_config(
            {
                "ADUANMY_LANGUAGE_MODEL_PROVIDER": "ollama",
                "ADUANMY_OLLAMA_MODEL": "qwen2.5:1.5b",
            }
        )
    )

    if not isinstance(model, OllamaLanguageModel):
        raise AssertionError("composition did not build Ollama adapter")
    try:
        assert model.model_name == "qwen2.5:1.5b"
    finally:
        model.close()
