import time

from conftest import apple, cup, lidar, person, see

from canuseeme_core.actions.types import NOT_VISIBLE, SOURCE_REPLAN, ActionRequest
from canuseeme_core.safety import reasons
from canuseeme_core.safety.policies import SafetyContext


def evaluate(runtime, request):
    return runtime.safety.evaluate(request, SafetyContext(runtime.world.snapshot(), time.time()))


def test_chat_never_moves_the_robot(runtime):
    request = ActionRequest("move", params={"direction": "forward"}, utterance="hola, ¿cómo te llamas?")
    assert evaluate(runtime, request).reason == reasons.NOT_A_COMMAND


def test_go_to_visible_apple_is_allowed(runtime):
    see(runtime, objects=[apple()])
    verdict = evaluate(runtime, ActionRequest("go_to", "apple_1", utterance="ve hacia la manzana"))
    assert verdict.allowed


def test_go_to_missing_apple_is_denied(runtime):
    see(runtime, objects=[cup()])
    verdict = evaluate(runtime, ActionRequest("go_to", NOT_VISIBLE, utterance="ve hacia la manzana"))
    assert verdict.reason == reasons.TARGET_NOT_FOUND


def test_llm_cannot_swap_the_target(runtime):
    see(runtime, objects=[cup()])
    verdict = evaluate(runtime, ActionRequest("go_to", "cup_1", utterance="ve hacia la manzana"))
    assert verdict.reason == reasons.TARGET_NOT_MENTIONED


def test_person_target_by_name_or_pointing_words(runtime):
    see(runtime, people=[person("Ana")])
    assert evaluate(runtime, ActionRequest("go_to", "Ana", utterance="ve con Ana")).allowed
    assert evaluate(runtime, ActionRequest("go_to", "Ana", utterance="ven aquí")).allowed


def test_params_are_clamped(runtime):
    verdict = evaluate(
        runtime, ActionRequest("move", params={"direction": "forward", "distance_m": 5}, utterance="avanza 5 metros")
    )
    assert verdict.allowed
    assert verdict.request.params["distance_m"] == 1.0


def test_unknown_action_is_denied(runtime):
    assert evaluate(runtime, ActionRequest("fly", utterance="vuela")).reason == reasons.UNKNOWN_ACTION


def test_obstacle_blocks_moving_forward_but_not_backward(runtime):
    runtime.world.update_lidar(lidar(front_range_m=0.2))
    forward = ActionRequest("move", params={"direction": "forward"}, utterance="avanza")
    backward = ActionRequest("move", params={"direction": "backward"}, utterance="retrocede")
    assert evaluate(runtime, forward).reason == reasons.OBSTACLE
    assert evaluate(runtime, backward).allowed


def test_lidar_required_blocks_motion_without_data(runtime):
    runtime.config.sensors.lidar_required = True
    verdict = evaluate(runtime, ActionRequest("move", params={"direction": "forward"}, utterance="avanza"))
    assert verdict.reason == reasons.SENSOR_UNAVAILABLE


def test_repeated_action_loop_is_broken(runtime):
    request = ActionRequest("turn", params={"direction": "left"}, source=SOURCE_REPLAN)
    results = [evaluate(runtime, request) for _ in range(4)]
    assert [r.allowed for r in results] == [True, True, True, False]
    assert results[-1].reason == reasons.REPEATED_ACTION


def test_stop_is_always_allowed(runtime):
    for _ in range(10):
        assert evaluate(runtime, ActionRequest("stop", utterance="para")).allowed
