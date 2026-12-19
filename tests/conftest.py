"""Fixtures with no hardware: mock robot, in-memory DB, fake LLM/TTS, hand-made world."""

import time
from pathlib import Path

import numpy as np
import pytest

from canuseeme_core.config import load_config
from canuseeme_core.runtime import build_runtime
from canuseeme_core.world.types import LidarScan, ObjectObservation, PersonObservation

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def config():
    config = load_config(ROOT / "config" / "canuseeme.yaml", use_env=False)  # ignore your .env
    config.identity.context_path = None
    config.memory.db_path = ":memory:"
    config.robot.adapter = "mock"
    return config


@pytest.fixture
def runtime(config):
    runtime = build_runtime(config, with_vision=False, with_listener=False)
    yield runtime
    runtime.memory.close()


def apple(bearing=0.0, distance=1.0, id_="apple_1"):
    return ObjectObservation(id_, "apple", 0.9, bearing, distance, "camera", time.time())


def cup(bearing=20.0, distance=0.8):
    return ObjectObservation("cup_1", "cup", 0.9, bearing, distance, "camera", time.time())


def person(name="Ana", person_id=1, bearing=0.0, distance=1.5):
    return PersonObservation(name or "unknown_1", person_id, name, 0.8, bearing, distance, "camera", time.time())


def lidar(range_m=3.0, front_range_m=None):
    ranges = np.full(360, range_m, dtype=np.float32)
    if front_range_m is not None:
        ranges[170:191] = front_range_m  # angles -10..+10 with angle_min -180
    return LidarScan(-180.0, 1.0, ranges, 0.05, 12.0, time.time())


def see(runtime, people=(), objects=()):
    runtime.world.update_vision(list(people), list(objects), time.time())


class FakeLLM:
    """Returns scripted JSON replies in order and records the prompts."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls: list[tuple[list[dict], dict | None]] = []

    def complete_json(self, messages, schema):
        self.calls.append((messages, schema))
        return self.replies.pop(0) if self.replies else None

    def complete_text(self, messages, max_tokens):
        self.calls.append((messages, None))
        return "summary"


class FakeTTS:
    def __init__(self):
        self.said: list[str] = []

    def speak(self, text):
        self.said.append(text)
