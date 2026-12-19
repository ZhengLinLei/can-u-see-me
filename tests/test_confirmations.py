import random

from conftest import apple, person

from canuseeme.confirmations import Confirmations
from canuseeme.settings import TalkerSettings
from canuseeme_core.actions.types import ActionRequest
from canuseeme_core.world.types import WorldSnapshot


ALIASES = {"apple": ["manzana"], "bottle": ["botella"]}


def confirm(request, snapshot=WorldSnapshot(0.0), settings=None):
    return Confirmations(settings or TalkerSettings(), ALIASES, random.Random(0)).phrase(request, snapshot)


def test_object_target_uses_its_spoken_name():
    snapshot = WorldSnapshot(0.0, objects=(apple(),))
    assert "la manzana" in confirm(ActionRequest("go_to", "apple_1"), snapshot)


def test_person_target_uses_the_name_or_ti():
    known = WorldSnapshot(0.0, people=(person("Ana"),))
    unknown = WorldSnapshot(0.0, people=(person(None, None),))
    assert "Ana" in confirm(ActionRequest("look_at", "Ana"), known)
    assert "ti" in confirm(ActionRequest("go_to", "unknown_1"), unknown)


def test_direction_specific_template_wins():
    assert confirm(ActionRequest("turn", params={"direction": "around"})) in ("¡Media vuelta!", "Me doy la vuelta.")
    assert "a la izquierda" in confirm(ActionRequest("turn", params={"direction": "left"}))


def test_unknown_action_falls_back_to_default():
    assert confirm(ActionRequest("jump")) in ("¡Hecho!", "Vale.")


def test_never_the_same_phrase_twice_in_a_row():
    confirmations = Confirmations(TalkerSettings(), ALIASES, random.Random(1))
    request = ActionRequest("move", params={"direction": "forward"})
    phrases = [confirmations.phrase(request, WorldSnapshot(0.0)) for _ in range(6)]
    assert all(a != b for a, b in zip(phrases, phrases[1:]))


def test_templates_are_configurable():
    settings = TalkerSettings(confirmations={"sit": ["Sentado, {target}."]}, words={})
    assert confirm(ActionRequest("sit"), settings=settings) == "Sentado, ."


def test_denial_names_what_the_person_asked_for():
    confirmations = Confirmations(TalkerSettings(), ALIASES, random.Random(0))
    request = ActionRequest("go_to", "not_visible", utterance="ve hacia la botella")
    assert "la botella" in confirmations.denial(request, "target_not_found", WorldSnapshot(0.0))


def test_denial_without_template_falls_back_to_llm():
    confirmations = Confirmations(TalkerSettings(), ALIASES)
    assert confirmations.denial(ActionRequest("go_to"), "some_custom_reason", WorldSnapshot(0.0)) is None
