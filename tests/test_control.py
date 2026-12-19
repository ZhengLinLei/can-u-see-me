from conftest import apple, lidar, see

from canuseeme_core.actions.types import ActionRequest
from canuseeme_core.control.tasks import TaskStatus, build_task
from canuseeme_core.perception.geometry import bearing_deg, distance_from_height
from canuseeme_core.world.types import WorldSnapshot


def run(runtime, request, ticks=400, dt=0.05, between_ticks=None):
    """Ticks a task in simulated time; returns the final result."""
    finished = []
    runtime.executor._on_finished = lambda req, result: finished.append(result)
    runtime.executor.submit(build_task(request, runtime.catalog.get(request.name), runtime.config.control))
    now = runtime.executor._current.started_at
    for i in range(ticks):
        now += dt
        if between_ticks:
            between_ticks(i)
        runtime.executor.step(now)
        if finished:
            return finished[0]
    return None


def test_move_runs_for_distance_over_speed(runtime):
    result = run(runtime, ActionRequest("move", params={"direction": "forward", "distance_m": 0.3}))
    assert result.status is TaskStatus.SUCCEEDED
    assert ("velocity", 0.15, 0.0, 0.0) in runtime.robot.calls
    assert runtime.robot.calls[-1] == ("stop",)


def test_move_stops_when_obstacle_appears_midway(runtime):
    def obstacle_after_a_while(i):
        runtime.world.update_lidar(lidar(front_range_m=0.2 if i > 5 else 3.0))

    result = run(runtime, ActionRequest("move", params={"direction": "forward", "distance_m": 1.0}), between_ticks=obstacle_after_a_while)
    assert result.status is TaskStatus.FAILED
    assert result.reason == "obstacle"


def test_go_to_arrives_when_close(runtime):
    distances = iter([1.0, 0.8, 0.6, 0.3])

    def approach(i):
        see(runtime, objects=[apple(distance=next(distances, 0.3))])

    see(runtime, objects=[apple()])
    result = run(runtime, ActionRequest("go_to", "apple_1"), between_ticks=approach)
    assert result.status is TaskStatus.SUCCEEDED


def test_go_to_turns_first_when_target_is_to_the_side(runtime):
    see(runtime, objects=[apple(bearing=40.0)])
    run(runtime, ActionRequest("go_to", "apple_1"), ticks=1)
    assert runtime.robot.calls[0] == ("velocity", 0.0, 0.0, 45.0)


def test_stop_all_clears_task(runtime):
    runtime.executor.submit(build_task(ActionRequest("turn"), runtime.catalog.get("turn"), runtime.config.control))
    runtime.executor.stop_all()
    assert runtime.executor.current_request() is None
    assert runtime.robot.calls[-1] == ("stop",)


def test_geometry():
    assert bearing_deg(320, 640, 62) == 0
    assert bearing_deg(0, 640, 62) > 30  # left edge -> positive (left)
    assert round(distance_from_height(100, 480, 49, 0.22), 2) == 1.16


def test_lidar_sector():
    scan = lidar(range_m=3.0, front_range_m=0.5)
    assert scan.min_range(0.0, 15) == 0.5
    assert scan.min_range(90.0, 15) == 3.0
    assert WorldSnapshot(0.0, lidar=scan).lidar.nearest() == (0.5, -10.0)
