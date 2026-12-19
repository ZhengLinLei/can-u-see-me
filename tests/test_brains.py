import time

from conftest import FakeLLM, FakeTTS, apple, cup, lidar, see

from canuseeme.brain import TalkingBrain
from canuseeme.settings import TalkerSettings
from canuseeme_core.actions.types import ActionRequest
from canuseeme_core.events import ActionFinished, Outcome, Utterance
from canuseeme_mini.brain import SilentBrain
from canuseeme_mini.settings import MiniSettings


def reply(say, action=None):
    return {"action": action, "say": say, "remember": [], "new_person_name": None}


def talk(brain, text):
    brain.dispatch(Utterance(text, time.time()))


# --- canuseeme (talking) ------------------------------------------------------


def test_greeting_does_not_move(runtime):
    llm, tts = FakeLLM(reply("¡Hola! Soy Duck.")), FakeTTS()
    brain = TalkingBrain(runtime, llm, tts, TalkerSettings())
    talk(brain, "hola, ¿cómo te llamas?")
    assert tts.said == ["¡Hola! Soy Duck."]
    assert runtime.executor.current_request() is None


def test_chat_cannot_produce_actions(runtime):
    llm, tts = FakeLLM(reply("¡Voy!", {"name": "move", "params": {"direction": "forward"}})), FakeTTS()
    brain = TalkingBrain(runtime, llm, tts, TalkerSettings())
    talk(brain, "hola, ¿qué tal?")
    assert llm.calls[0][1]["properties"]["action"] == {"type": "null"}  # grammar forbids actions
    assert runtime.executor.current_request() is None


def test_clear_order_is_decided_by_parser_and_confirmed_without_llm(runtime):
    see(runtime, objects=[apple()])
    llm, tts = FakeLLM(), FakeTTS()
    brain = TalkingBrain(runtime, llm, tts, TalkerSettings())
    talk(brain, "ve hacia la manzana")
    assert runtime.executor.current_request().describe() == "go_to apple_1"
    assert llm.calls == []
    assert tts.said[0] in ("¡Voy hacia la manzana!", "Vale, voy hacia la manzana.")


def test_unclear_order_lets_llm_pick_the_action(runtime):
    llm = FakeLLM(reply("¡A bailar!", {"name": "dance"}))
    tts = FakeTTS()
    brain = TalkingBrain(runtime, llm, tts, TalkerSettings())
    talk(brain, "baila y luego saluda")  # two actions: the keyword parser gives up
    assert runtime.executor.current_request().name == "dance"


def test_missing_apple_is_explained_without_llm(runtime):
    see(runtime, objects=[cup()])
    llm, tts = FakeLLM(), FakeTTS()
    brain = TalkingBrain(runtime, llm, tts, TalkerSettings())
    talk(brain, "ve hacia la manzana")
    assert tts.said[0] in ("No veo la manzana por aquí.", "Lo siento, no encuentro la manzana.")
    assert runtime.executor.current_request() is None
    assert llm.calls == []


def test_denial_without_template_is_explained_by_llm(runtime):
    see(runtime, objects=[cup()])
    llm, tts = FakeLLM(reply("No veo ninguna manzana, solo una taza.")), FakeTTS()
    brain = TalkingBrain(runtime, llm, tts, TalkerSettings(denials={}))
    talk(brain, "ve hacia la manzana")
    assert tts.said == ["No veo ninguna manzana, solo una taza."]
    assert "you can NOT go_to not_visible" in llm.calls[0][0][0]["content"]


def test_obstacle_during_action_feeds_back_to_llm(runtime):
    llm, tts = FakeLLM(reply("Hay algo delante, no puedo seguir.")), FakeTTS()
    brain = TalkingBrain(runtime, llm, tts, TalkerSettings())
    request = ActionRequest("move", params={"direction": "forward"}, utterance="avanza")
    brain.dispatch(ActionFinished(request, Outcome.FAILED, "obstacle", "obstacle 0.20 m ahead", time.time()))
    assert tts.said == ["Hay algo delante, no puedo seguir."]
    assert "obstacle 0.20 m ahead" in llm.calls[0][0][-1]["content"]


def test_replan_is_limited(runtime):
    llm = FakeLLM(
        reply("Lo rodeo.", {"name": "move", "params": {"direction": "forward", "distance_m": 0.3}}),
    )
    runtime.world.update_lidar(lidar(front_range_m=0.2))
    tts = FakeTTS()
    brain = TalkingBrain(runtime, llm, tts, TalkerSettings(max_replans=0))
    request = ActionRequest("move", params={"direction": "forward"}, utterance="avanza")
    brain.dispatch(ActionFinished(request, Outcome.FAILED, "obstacle", "obstacle ahead", time.time()))
    assert llm.calls[0][1]["properties"]["action"] == {"type": "null"}  # no actions offered
    assert runtime.executor.current_request() is None


def test_repeated_answer_is_regenerated(runtime):
    llm = FakeLLM(reply("Hola."), reply("Hola."), reply("¿Qué tal?"))
    tts = FakeTTS()
    brain = TalkingBrain(runtime, llm, tts, TalkerSettings())
    talk(brain, "hola")
    talk(brain, "hola otra vez")
    assert tts.said == ["Hola.", "¿Qué tal?"]


# --- canuseeme_mini (silent) --------------------------------------------------


def test_mini_keyword_order_without_llm(runtime):
    see(runtime, objects=[apple()])
    brain = SilentBrain(runtime, None, MiniSettings())
    talk(brain, "ve hacia la manzana")
    assert runtime.executor.current_request().name == "go_to"


def test_mini_ignores_chat(runtime):
    llm = FakeLLM()
    brain = SilentBrain(runtime, llm, MiniSettings())
    talk(brain, "qué bonito día hace hoy")
    assert llm.calls == [] and runtime.robot.calls == []


def test_mini_missing_target_shakes_head(runtime):
    brain = SilentBrain(runtime, None, MiniSettings())
    talk(brain, "ve hacia la manzana")
    assert runtime.robot.calls[-1] == ("gesture", "shake_head", {})


def test_mini_feedback_gesture_does_not_chain(runtime):
    brain = SilentBrain(runtime, None, MiniSettings())
    gesture = ActionRequest("shake_head", source="system")
    brain.dispatch(ActionFinished(gesture, Outcome.SUCCEEDED, None, "", time.time()))
    assert runtime.robot.calls == []
