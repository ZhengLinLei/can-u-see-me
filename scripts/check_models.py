"""Prints the model files the config needs but are missing, one per line: <config key> <path>.

    python scripts/check_models.py --config config/canuseeme.yaml
Reads .env like the app. Exit code 0 even when files are missing (RUN.local.sh decides).
"""

import argparse
from pathlib import Path

from canuseeme_core.config import Config, default_config_path, load_config

LOCAL_STT = {"whispercpp", "vosk"}


def needed(config: Config) -> list[tuple[str, str]]:
    files = [("vad.model_path", config.vad.model_path)]
    if config.stt.backend in LOCAL_STT:
        files.append(("stt.model_path", config.stt.model_path))
    if config.tts.backend == "piper":
        files.append(("tts.voice_path", config.tts.voice_path))
    if config.llm.enabled:
        files.append(("llm.model_path", config.llm.model_path))
    if config.vision.enabled and config.vision.faces.enabled:
        files.append(("vision.faces.detector_path", config.vision.faces.detector_path))
        files.append(("vision.faces.recognizer_path", config.vision.faces.recognizer_path))
    if config.vision.enabled and config.vision.objects.enabled:
        files.append(("vision.objects.model_path", config.vision.objects.model_path))
    return files


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config")
    parser.add_argument("--variant", default="canuseeme", help="picks config/<variant>.yaml when --config is not given")
    args = parser.parse_args()

    config = load_config(args.config, default=default_config_path(f"{args.variant}.yaml"))
    for key, path in needed(config):
        if not Path(path).exists():
            print(key, path)


if __name__ == "__main__":
    main()
