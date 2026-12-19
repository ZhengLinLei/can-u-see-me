import numpy as np
import pytest

from canuseeme_core.config import Config, from_dict
from canuseeme_core.perception.matching import match_embedding, normalize


def test_person_embeddings_and_facts(runtime):
    memory = runtime.memory
    ana = memory.create_person("Ana")
    memory.add_face_embedding(ana, np.ones(128, dtype=np.float32))
    memory.add_fact(ana, "has a dog named Toby")
    memory.add_fact(ana, "Has a dog named Toby")

    ids, matrix = memory.load_face_embeddings()
    assert ids == [ana] and matrix.shape == (1, 128)
    assert len(memory.get_facts(ana, 10)) == 1
    assert memory.search_facts(ana, "how is Toby?", 3)[0].text == "has a dog named Toby"


def test_face_matching():
    known = np.stack([normalize(np.array([1.0, 0.0])), normalize(np.array([0.0, 1.0]))])
    assert match_embedding(normalize(np.array([0.9, 0.1])), known, [10, 20], 0.5)[0] == 10
    assert match_embedding(normalize(np.array([-1.0, 0.0])), known, [10, 20], 0.5)[0] is None


def test_config_rejects_typos():
    with pytest.raises(ValueError, match="safty"):
        from_dict(Config, {"safty": {}})


def test_variant_config_extends_base(config):
    assert config.vision.objects.aliases["apple"] == ["manzana"]
    assert config.llm.model_path.endswith("models/llm/Qwen3-1.7B-Q4_K_M.gguf")
