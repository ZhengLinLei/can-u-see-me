from conftest import apple, person, see

from canuseeme_core.actions.keyword_parser import KeywordParser
from canuseeme_core.actions.types import NOT_VISIBLE
from canuseeme_core.text import PhraseMatcher, normalize


def parser(runtime):
    cfg = runtime.config
    return KeywordParser(runtime.catalog, cfg.vision.objects.aliases, cfg.safety.person_target_words)


def test_normalize():
    assert normalize("¡Párate, Duck!") == "parate duck"
    assert normalize("avanza 0,5 metros.") == "avanza 0.5 metros"


def test_phrase_matcher_uses_whole_words():
    matcher = PhraseMatcher(["ve"])
    assert matcher.matches("Ve hacia la manzana")
    assert not matcher.matches("¿ves la manzana?")


def test_schema_restricts_targets_to_what_is_in_view(runtime):
    schema = runtime.catalog.json_schema(["apple_1"])
    go_to = next(v for v in schema["anyOf"] if v.get("properties", {}).get("name") == {"const": "go_to"})
    assert go_to["properties"]["target"]["enum"] == ["apple_1", NOT_VISIBLE]
    assert {"type": "null"} in schema["anyOf"]


def test_parse_go_to_visible_object(runtime):
    see(runtime, objects=[apple()])
    request = parser(runtime).parse("ve hacia la manzana", runtime.world.snapshot())
    assert (request.name, request.target) == ("go_to", "apple_1")


def test_parse_go_to_missing_object(runtime):
    request = parser(runtime).parse("ve hacia la manzana", runtime.world.snapshot())
    assert (request.name, request.target) == ("go_to", NOT_VISIBLE)


def test_parse_person_by_name(runtime):
    see(runtime, people=[person("Ana")])
    request = parser(runtime).parse("mira a Ana", runtime.world.snapshot())
    assert (request.name, request.target) == ("look_at", "Ana")


def test_parse_params_with_units(runtime):
    request = parser(runtime).parse("avanza 50 cm", runtime.world.snapshot())
    assert request.name == "move"
    assert request.params == {"direction": "forward", "distance_m": 0.5}

    request = parser(runtime).parse("gira a la derecha", runtime.world.snapshot())
    assert (request.name, request.params) == ("turn", {"direction": "right"})


def test_chat_is_not_an_order(runtime):
    assert parser(runtime).parse("hola, ¿qué tal estás?", runtime.world.snapshot()) is None
