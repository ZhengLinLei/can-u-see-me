"""Entry point for talking robots: `canuseeme [--config path]`."""

import argparse
import os
import signal
import threading
from pathlib import Path

from canuseeme.brain import TalkingBrain
from canuseeme.settings import TalkerSettings
from canuseeme_core.audio.tts import create_tts
from canuseeme_core.config import default_config_path, from_dict, load_config
from canuseeme_core.env import load_env_file
from canuseeme_core.llm import create_llm
from canuseeme_core.runtime import build_runtime, setup_logging


def main() -> None:
    parser = argparse.ArgumentParser(description="Voice-controlled robot brain (talking robots)")
    parser.add_argument("--config", help="YAML config (default: $CANUSEEME_CONFIG or config/canuseeme.yaml)")
    parser.add_argument("--env-file", help="settings file (default: $CANUSEEME_ENV_FILE or ./.env)")
    parser.add_argument("--log-level", help="default: $CANUSEEME_LOG_LEVEL or INFO")
    args = parser.parse_args()

    load_env_file(Path(args.env_file) if args.env_file else None)
    setup_logging(args.log_level or os.environ.get("CANUSEEME_LOG_LEVEL") or "INFO")
    config = load_config(args.config, default=default_config_path("canuseeme.yaml"))
    if not config.llm.enabled:
        raise SystemExit("canuseeme needs llm.enabled: true (use canuseeme_mini for keyword-only robots)")
    settings = from_dict(TalkerSettings, config.behavior, "behavior")

    runtime = build_runtime(config)
    brain = TalkingBrain(runtime, create_llm(config.llm), create_tts(config.tts, config.audio), settings)

    halt = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: halt.set())  # docker stop
    runtime.start()
    try:
        brain.run(halt)
    except KeyboardInterrupt:
        pass
    finally:
        brain.shutdown()
        runtime.close()


if __name__ == "__main__":
    main()
