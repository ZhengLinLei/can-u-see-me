"""Typed configuration loaded from YAML.

Every field has a default, so a config file only needs what differs.
A file can start with `extends: base.yaml` to inherit another one.
Then `.env` and CANUSEEME__SECTION__KEY variables override any key (see env.py).
Relative paths (any field ending in `_path`) are resolved against the project
root, which is the parent of the folder holding the config file:
    config/canuseeme.yaml  ->  ./
"""

import dataclasses
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar, get_type_hints

import yaml

from canuseeme_core.env import env_overrides, load_env_file

CONFIG_ENV_VAR = "CANUSEEME_CONFIG"

T = TypeVar("T")


@dataclass
class IdentityConfig:
    name: str = "Duck"
    language: str = "Spanish"
    # Free text about the robot, its home and its people, added to the LLM prompt.
    # Reloaded when the file changes. Empty or missing file = no context.
    context_path: str | None = "context/context.txt"
    context_max_chars: int = 1000  # longer text is cut: prompt + context + history must fit llm.context_size


@dataclass
class AudioConfig:
    sample_rate: int = 16000
    frame_size: int = 512  # Silero VAD expects 512 samples per frame at 16 kHz
    input_device: int | str | None = None
    output_device: int | str | None = None


@dataclass
class VadConfig:
    model_path: str = "models/vad/silero_vad.onnx"
    threshold: float = 0.5
    min_silence_ms: int = 600
    min_speech_ms: int = 250
    pre_roll_ms: int = 300
    max_utterance_s: float = 12.0
    idle_timeout_s: float = 60.0


@dataclass
class ListenerConfig:
    wake_words: list[str] = field(default_factory=list)
    require_wake_word: bool = False
    conversation_window_s: float = 20.0
    stop_words: list[str] = field(default_factory=lambda: ["para", "parate", "alto", "stop", "quieto", "detente"])
    # "para" is also a preposition: only stop if the utterance starts with a
    # stop word or is this short ("¡para!", "para ya, Duck").
    stop_max_words: int = 3
    ignore_phrases: list[str] = field(default_factory=list)


@dataclass
class SttConfig:
    backend: str = "whispercpp"
    model_path: str = "models/stt/ggml-base.bin"
    language: str = "es"
    threads: int = 4
    # Words to expect, so short orders are spelled right (whisper.cpp's initial_prompt).
    # "auto" = the robot's name + every keyword in actions.yaml; null or "" = none.
    prompt: str | None = "auto"
    options: dict[str, Any] = field(default_factory=dict)


@dataclass
class TtsConfig:
    backend: str = "piper"
    voice_path: str = "models/tts/es_ES-davefx-medium.onnx"
    options: dict[str, Any] = field(default_factory=dict)


@dataclass
class LlmConfig:
    enabled: bool = True
    backend: str = "llamacpp"
    model_path: str = "models/llm/Qwen3-1.7B-Q4_K_M.gguf"
    context_size: int = 2048
    threads: int = 4
    gpu_layers: int = 0
    chat_format: str | None = "chatml"
    temperature: float = 0.3
    max_tokens: int = 160
    repeat_penalty: float = 1.1
    prompt_suffix: str = " /no_think"  # Qwen3 soft switch; empty for other models


@dataclass
class CameraConfig:
    index: int = 0
    width: int = 640
    height: int = 480
    hfov_deg: float = 62.0
    vfov_deg: float = 49.0


@dataclass
class FacesConfig:
    enabled: bool = True
    detector_path: str = "models/vision/face_detection_yunet_2023mar.onnx"
    recognizer_path: str = "models/vision/face_recognition_sface_2021dec.onnx"
    detection_score: float = 0.8
    match_threshold: float = 0.363
    enroll_samples: int = 5
    min_enroll_samples: int = 3
    face_height_m: float = 0.22


@dataclass
class ObjectsConfig:
    enabled: bool = True
    model_path: str = "models/vision/yolo11n.onnx"
    labels_path: str | None = None  # one label per line; None = COCO
    score: float = 0.45
    input_size: int = 640
    interval_s: float = 0.5
    known_heights_m: dict[str, float] = field(default_factory=dict)
    aliases: dict[str, list[str]] = field(default_factory=dict)


@dataclass
class VisionConfig:
    enabled: bool = True
    fps: float = 4.0
    object_ttl_s: float = 2.0
    camera: CameraConfig = field(default_factory=CameraConfig)
    faces: FacesConfig = field(default_factory=FacesConfig)
    objects: ObjectsConfig = field(default_factory=ObjectsConfig)


@dataclass
class MemoryConfig:
    db_path: str = "data/memory.db"
    schema_path: str = "db/init.sql"
    max_facts_per_person: int = 8


@dataclass
class SensorsConfig:
    lidar_required: bool = False
    lidar_stale_s: float = 0.5
    proximity_stale_s: float = 0.5
    fuse_lidar_distance: bool = True
    lidar_fusion_half_width_deg: float = 3.0


@dataclass
class SafetyConfig:
    policies: list[str] = field(
        default_factory=lambda: [
            "catalog",
            "command_intent",
            "target_grounding",
            "target_mention",
            "obstacle",
            "rate_limit",
        ]
    )
    clamp_params: bool = True
    stop_distance_m: float = 0.30
    footprint_radius_m: float = 0.15
    sector_half_width_deg: float = 30.0
    rate_window_s: float = 10.0
    max_actions_per_window: int = 6
    max_identical_actions: int = 3
    # Words that point at the speaker ("ven aquí", "mírame") for person targets.
    person_target_words: list[str] = field(default_factory=lambda: ["aqui", "a mi", "conmigo", "mirame", "ven", "me"])
    options: dict[str, Any] = field(default_factory=dict)  # for custom policies


@dataclass
class ControlConfig:
    hz: float = 20.0
    linear_speed: float = 0.15  # m/s
    strafe_speed: float = 0.10  # m/s
    angular_speed_deg: float = 45.0  # deg/s
    arrive_distance_m: float = 0.40
    bearing_tolerance_deg: float = 10.0
    steering_gain: float = 0.8
    goto_timeout_s: float = 30.0
    target_lost_timeout_s: float = 2.0
    gesture_duration_s: float = 2.0


@dataclass
class RobotConfig:
    adapter: str = "mock"
    options: dict[str, Any] = field(default_factory=dict)


@dataclass
class ActionsConfig:
    catalog_path: str = "config/actions.yaml"


@dataclass
class Config:
    identity: IdentityConfig = field(default_factory=IdentityConfig)
    audio: AudioConfig = field(default_factory=AudioConfig)
    vad: VadConfig = field(default_factory=VadConfig)
    listener: ListenerConfig = field(default_factory=ListenerConfig)
    stt: SttConfig = field(default_factory=SttConfig)
    tts: TtsConfig = field(default_factory=TtsConfig)
    llm: LlmConfig = field(default_factory=LlmConfig)
    vision: VisionConfig = field(default_factory=VisionConfig)
    memory: MemoryConfig = field(default_factory=MemoryConfig)
    sensors: SensorsConfig = field(default_factory=SensorsConfig)
    safety: SafetyConfig = field(default_factory=SafetyConfig)
    control: ControlConfig = field(default_factory=ControlConfig)
    robot: RobotConfig = field(default_factory=RobotConfig)
    actions: ActionsConfig = field(default_factory=ActionsConfig)
    behavior: dict[str, Any] = field(default_factory=dict)  # variant-specific, parsed by each variant
    root: Path = field(default_factory=Path.cwd)  # set by load_config, not read from YAML


def from_dict(cls: type[T], data: dict[str, Any] | None, where: str = "") -> T:
    """Builds a (nested) dataclass from a dict, rejecting unknown keys to catch typos."""
    data = data or {}
    hints = get_type_hints(cls)
    known = {f.name for f in dataclasses.fields(cls)}
    unknown = sorted(set(data) - known)
    if unknown:
        raise ValueError(f"unknown config keys in '{where or 'root'}': {unknown}")

    kwargs = {}
    for name, value in data.items():
        hint = hints[name]
        if isinstance(hint, type) and dataclasses.is_dataclass(hint):
            value = from_dict(hint, value, f"{where}.{name}" if where else name)
        kwargs[name] = value
    return cls(**kwargs)


def _resolve_paths(obj: Any, root: Path) -> None:
    for f in dataclasses.fields(obj):
        value = getattr(obj, f.name)
        if dataclasses.is_dataclass(value):
            _resolve_paths(value, root)
        elif (
            f.name.endswith("_path")
            and isinstance(value, str)
            and value not in ("", ":memory:")
            and not Path(value).is_absolute()
        ):
            setattr(obj, f.name, str(root / value))


def _merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Deep merge: nested dicts merge, everything else (lists too) is replaced."""
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _read_yaml(path: Path) -> dict[str, Any]:
    """Reads a config file, following `extends: other.yaml` (relative to this file)."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    parent = raw.pop("extends", None)
    if parent:
        raw = _merge(_read_yaml((path.parent / parent).resolve()), raw)
    return raw


def default_config_path(filename: str) -> Path:
    """config/<filename> in the current folder, else in the repo this package runs from."""
    candidates = [Path.cwd() / "config" / filename, Path(__file__).resolve().parents[2] / "config" / filename]
    return next((p for p in candidates if p.is_file()), candidates[0])


def load_config(path: str | Path | None = None, default: str | Path | None = None, use_env: bool = True) -> Config:
    """Loads, in order of preference: `path`, $CANUSEEME_CONFIG, `default`.
    With use_env, .env is read first and CANUSEEME__* variables override the YAML."""
    if use_env:
        load_env_file()
    chosen = path or (os.environ.get(CONFIG_ENV_VAR) if use_env else None) or default
    if not chosen:
        raise ValueError(f"no config file given (use --config or ${CONFIG_ENV_VAR})")

    config_path = Path(chosen).expanduser().resolve()
    raw = _read_yaml(config_path)
    if use_env:
        raw = _merge(raw, env_overrides())
    config = from_dict(Config, raw)
    config.root = config_path.parent.parent
    _resolve_paths(config, config.root)
    return config
