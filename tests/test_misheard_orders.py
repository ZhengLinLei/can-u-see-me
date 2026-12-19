"""Orders as Whisper really wrote them (recorded through speakers and mic) and spoken numbers."""

import pytest
from test_actions import parser

from canuseeme_core.audio.stt import vocabulary_prompt
from canuseeme_core.text import PhraseMatcher, fold, words_to_numbers


def test_sound_alike_spelling():
    assert fold("abanza") == fold("avanza")
    assert PhraseMatcher(["ve hacia"]).matches("Be asia la manzana")
    assert PhraseMatcher(["llevame"]).matches("yébame")
    assert not PhraseMatcher(["ve"]).matches("¿ves la manzana?")  # still whole words


def test_one_wrong_letter_only_for_long_words():
    assert PhraseMatcher(["sientate"], fuzzy=True).matches("¡Síntate!")
    assert not PhraseMatcher(["sientate"]).matches("¡Síntate!")  # off unless asked for
    assert not PhraseMatcher(["camina"], fuzzy=True).matches("el camino es largo")  # too short
    assert not PhraseMatcher(["sientate"], fuzzy=True).matches("siete")


@pytest.mark.parametrize(
    "text, expected",
    [
        ("avanza un metro", "avanza 1 metro"),
        ("retrocede dos pasos", "retrocede 2 pasos"),
        ("gira cuarenta y cinco grados", "gira 45 grados"),
        ("gira ciento ochenta grados", "gira 180 grados"),
        ("avanza medio metro", "avanza 0.5 metro"),
        ("avanza 30 cm", "avanza 30 cm"),
    ],
)
def test_words_to_numbers(text, expected):
    assert words_to_numbers(text) == expected


@pytest.mark.parametrize(
    "heard, name, params",
    [
        ("Abanza un metro.", "move", {"direction": "forward", "distance_m": 1.0}),
        ("retrocede, dos pasos.", "move", {"direction": "backward", "distance_m": 0.2}),
        ("¡Síntate!", "sit", {}),
        ("baila un poco.", "dance", {}),
        ("levantate.", "stand", {}),
        ("date la vuelta.", "turn", {"direction": "around"}),
        ("Gira cuarenta y cinco grados a la izquierda", "turn", {"direction": "left", "angle_deg": 45.0}),
        ("Gira media vuelta", "turn", {"direction": "around"}),
    ],
)
def test_misheard_orders_still_parse(runtime, heard, name, params):
    request = parser(runtime).parse(heard, runtime.world.snapshot())
    assert request is not None, heard
    assert (request.name, request.params) == (name, params)


@pytest.mark.parametrize("chat", ["Hola, ¿qué tal les estás?", "¿Qué hora es?", "Hola, ¿cómo te llamas?", "siete"])
def test_chat_is_still_not_an_order(runtime, chat):
    assert parser(runtime).parse(chat, runtime.world.snapshot()) is None


def test_vocabulary_prompt_lists_name_and_keywords_once(runtime):
    prompt = vocabulary_prompt("Duck", runtime.catalog)
    assert prompt.startswith("Duck, ") and prompt.endswith(".")
    words = prompt[:-1].split(", ")
    assert "avanza" in words and "sientate" in words and len(words) == len(set(words))
