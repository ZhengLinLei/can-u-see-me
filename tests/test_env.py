import os
import time

import pytest
from conftest import ROOT, FakeLLM, FakeTTS

from canuseeme.brain import TalkingBrain
from canuseeme.settings import TalkerSettings
from canuseeme_core.config import load_config
from canuseeme_core.context import ContextFile
from canuseeme_core.env import ENV_FILE_VAR, env_overrides, parse_env_file
from canuseeme_core.events import Utterance


@pytest.fixture
def clean_env(monkeypatch):
    """No CANUSEEME* variables from the shell, and whatever .env loading sets is undone."""
    saved = dict(os.environ)
    for name in list(os.environ):
        if name.startswith("CANUSEEME"):
            monkeypatch.delenv(name)
    yield monkeypatch
    os.environ.clear()
    os.environ.update(saved)


def test_env_file_syntax(tmp_path):
    path = tmp_path / ".env"
    path.write_text(
        "# comment\n"
        "\n"
        "PLAIN=hello world # note\n"
        "export EXPORTED=1\n"
        'DOUBLE=" /no_think"  # kept with its space\n'
        "SINGLE='a # not a comment'\n"
        "EMPTY=\n"
    )
    assert parse_env_file(path) == {
        "PLAIN": "hello world",
        "EXPORTED": "1",
        "DOUBLE": " /no_think",
        "SINGLE": "a # not a comment",
        "EMPTY": "",
    }


def test_overrides_are_nested_and_typed():
    overrides = env_overrides(
        {
            "CANUSEEME__LLM__CONTEXT_SIZE": "4096",
            "CANUSEEME__LLM__PROMPT_SUFFIX": " /no_think",
            "CANUSEEME__VISION__CAMERA__INDEX": "1",
            "CANUSEEME__LISTENER__WAKE_WORDS": "[robi, robot]",
            "CANUSEEME__AUDIO__INPUT_DEVICE": "null",
            "CANUSEEME_CONFIG": "ignored, single underscore",
            "OTHER": "ignored",
        }
    )
    assert overrides == {
        "llm": {"context_size": 4096, "prompt_suffix": " /no_think"},
        "vision": {"camera": {"index": 1}},
        "listener": {"wake_words": ["robi", "robot"]},
        "audio": {"input_device": None},
    }


def test_env_file_overrides_yaml_and_shell_wins(clean_env, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "CANUSEEME__LLM__CONTEXT_SIZE=4096\n"
        "CANUSEEME__IDENTITY__NAME=Robi\n"
        "CANUSEEME__ROBOT__OPTIONS__BASE_URL=http://10.0.0.2:9000\n"
        "CANUSEEME__BEHAVIOR__MAX_REPLANS=2\n"
    )
    clean_env.setenv(ENV_FILE_VAR, str(env_file))
    clean_env.setenv("CANUSEEME__IDENTITY__NAME", "Shell")

    config = load_config(ROOT / "config" / "canuseeme.yaml")
    assert config.llm.context_size == 4096
    assert config.identity.name == "Shell"
    assert config.robot.options == {"base_url": "http://10.0.0.2:9000"}
    assert config.behavior["max_replans"] == 2
    assert config.vision.camera.width == 640  # untouched keys keep the YAML value
    assert config.identity.context_path == str(ROOT / "context" / "context.txt")


def test_env_picks_the_config_file(clean_env, tmp_path):
    clean_env.setenv(ENV_FILE_VAR, str(tmp_path / "missing.env"))
    with pytest.raises(FileNotFoundError):
        load_config(default=ROOT / "config" / "canuseeme.yaml")

    clean_env.setenv(ENV_FILE_VAR, str(tmp_path / ".env"))
    (tmp_path / ".env").write_text(f"CANUSEEME_CONFIG={ROOT / 'config' / 'canuseeme_mini.yaml'}\n")
    assert load_config(default=ROOT / "config" / "canuseeme.yaml").llm.context_size == 1024


def test_env_typo_is_rejected(clean_env):
    clean_env.setenv("CANUSEEME__LLM__CONTEXT_SIZ", "4096")
    with pytest.raises(ValueError, match="context_siz"):
        load_config(ROOT / "config" / "canuseeme.yaml")


def test_context_file_reloads_and_skips_comments(tmp_path):
    path = tmp_path / "context.txt"
    context = ContextFile(str(path), max_chars=40)
    assert context.text() == ""  # missing file is fine

    path.write_text("# note for the editor\nYou live with Ana.\n")
    assert context.text() == "You live with Ana."

    path.write_text("Line one is here.\nLine two is here.\nLine three is too long.\n")
    os.utime(path, (time.time() + 5, time.time() + 5))  # make sure the mtime changes
    assert context.text() == "Line one is here.\nLine two is here."  # cut at a line, <= 40 chars


def test_context_reaches_the_prompt(runtime, tmp_path):
    path = tmp_path / "context.txt"
    path.write_text("Your charging dock is in the living room.")
    runtime.config.identity.context_path = str(path)
    llm = FakeLLM({"action": None, "say": "Está en el salón.", "remember": [], "new_person_name": None})
    brain = TalkingBrain(runtime, llm, FakeTTS(), TalkerSettings())
    brain.dispatch(Utterance("¿dónde está tu cargador?", time.time()))
    system = llm.calls[0][0][0]["content"]
    assert "CONTEXT" in system and "charging dock is in the living room" in system
