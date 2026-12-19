# canuseeme

Voice + vision brain for small walking robots (reference: Microduck / Open Duck Mini,
XGO-Mini). It listens, sees, remembers people, and sends **safe** orders to the robot's
locomotion controller. Everything runs on the robot's board (4 GB RAM target), in one
Docker container.

| Variant | For | Input | Output |
|---|---|---|---|
| `canuseeme` | robots that talk | voice + camera | spoken reply + optional action |
| `canuseeme_mini` | robots that don't talk | voice + camera | action only; feedback with gestures |

## How it works

```
 mic ─► VAD ─► STT ─► Listener ──(stop words: robot stops right here)
                         │
                         ▼ events
 camera ─► faces + objects ─► WorldModel ◄── lidar / proximity (robot adapter)
                                   │
                         ┌─────────▼───────────┐
                         │  Brain (event loop) │  deterministic logic
                         │  1. keyword parser  │  clear orders, no LLM
                         │  2. LLM (in-process)│  wording / unclear orders
                         │  3. safety pipeline │  every action, no exceptions
                         └─────────┬───────────┘
                                   ▼
                    Executor (20 Hz, re-checks obstacles every tick)
                                   ▼
                 Robot adapter: mock | http | ros2 | your own
```

**Who decides an action.** Small LLMs are unreliable at it, so the deterministic path goes first:

1. Chat (no order words): the LLM replies; the JSON grammar does not even allow an action.
2. Clear order ("ve hacia la manzana"): the keyword parser decides, safety checks, and a
   template answers instantly ("¡Voy hacia la manzana!" / "No veo la manzana por aquí."),
   so what it says never contradicts what it does (`behavior.confirmations`, `behavior.denials`).
3. Order the parser can't read ("baila y luego saluda"): the LLM proposes, safety checks.

**Anti-hallucination, all deterministic:**

| Guard | Stops |
|---|---|
| JSON grammar from the action catalog | unknown actions, invented target ids, broken JSON |
| `command_intent` policy | moving on "hola, ¿cómo te llamas?" |
| `target_grounding` policy | going to things that are not in view |
| `target_mention` policy | "ve a la manzana" → LLM picks the cup |
| `catalog` policy | out-of-range params (clamped) |
| `obstacle` policy + per-tick checks | collisions (lidar / proximity) |
| `rate_limit` policy | action loops |
| reply checks | repeated answers, naming objects not in view (one retry) |
| few-shot examples (`behavior.examples`) | vague or off-style replies from small models |
| memory filter | facts about people who aren't there |

**Feedback.** If an action is denied or fails (obstacle, lost target, timeout), the talking
brain tells the LLM with an `EVENT` and speaks a natural explanation; the LLM may try one
alternative action (`behavior.max_replans`), which goes through safety again. The mini
brain maps the reason to a gesture (`behavior.feedback_gestures`).

## Models (4 GB board)

| Role | canuseeme | canuseeme_mini | Swap via |
|---|---|---|---|
| VAD | Silero (ONNX) ~30 MB | same | `vad.model_path` |
| STT | whisper.cpp `base` ~200 MB | Vosk small-es ~150 MB | `stt.backend` |
| LLM | Qwen3-1.7B Q4_K_M ~1.4 GB | Qwen3-0.6B Q4_K_M ~0.6 GB, or off | `llm.model_path` (any GGUF) |
| Faces | YuNet + SFace ~50 MB | same | `vision.faces` |
| Objects | YOLO11n ONNX ~150 MB | same | `vision.objects` (any YOLOv8/11 export) |
| TTS | Piper `es_ES` medium ~120 MB | none | `tts.backend` |
| **Total incl. OS** | **~2.7 GB** | **~1.4 GB** (~0.9 GB without LLM) | |

## Layout

```
.env.example           every setting as an environment variable (copy to .env)
CLEAN.sh RUN.local.sh RUN.sh BUILD.sh EXPORT.sh TEST.sh   see Scripts
context/               context.txt: what the robot knows about itself and its home
config/
  base.yaml            shared settings (vision, safety, robot adapter...)
  canuseeme.yaml        talking variant (extends base)
  canuseeme_mini.yaml   silent variant (extends base)
  actions.yaml         what the robot can do: keywords, params, limits, executors
src/
  canuseeme_core/       shared deterministic brain
    actions/           catalog, keyword parser
    audio/             mic, VAD, listener, stt/ and tts/ backends
    brain/base.py      BaseBrain: the template for your own brain
    control/           tasks (move, turn, go_to, look_at, gesture) + executor
    llm/               in-process llama.cpp backend
    memory/            SQLite: people, face embeddings, facts (FTS5 search), summaries
    perception/        camera, faces, objects, geometry, vision thread
    robot/             adapters: mock, http, ros2
    safety/            policies, obstacle checker, pipeline
    world/             world model and its text description for the LLM
  canuseeme/            talking brain
  canuseeme_mini/       silent brain
examples/              custom policy, custom robot adapter
docker/                Dockerfile, Dockerfile.ros2
deploy/                docker-compose.yml and how to deploy on the board
scripts/               download_models.sh, enroll_faces.py, check_models.py, lib.sh
tests/                 no hardware or models needed
```

## Run

On your computer, without Docker:

```bash
cp .env.example .env     # optional: every setting has a default
./RUN.local.sh           # or ./RUN.local.sh --mini
```

`RUN.local.sh` creates `.venv`, installs the packages, creates `context/context.txt` from the
example, offers to download missing models and starts the brain. On macOS it runs the LLM on
the GPU (Metal); allow camera and microphone for the terminal. Without `yolo11n.onnx` it runs
without object detection (see `scripts/download_models.sh` to export it).
`robot.adapter: mock` (default) logs commands instead of moving.

With Docker, on the board:

```bash
./BUILD.sh               # ./BUILD.sh --mini, --ros, --platform linux/arm64
./RUN.sh                 # ./RUN.sh --logs, ./RUN.sh --stop
```

More options, Docker Compose and building on another machine: [deploy/README.md](deploy/README.md).

## Configuration

Settings are read in this order, each one overriding the previous:

1. defaults in `src/canuseeme_core/config.py`
2. `config/base.yaml`, then the variant file (`config/canuseeme.yaml` or `canuseeme_mini.yaml`)
3. `.env` (copy `.env.example`)
4. variables set in your shell or in the container
5. `--config`, `--env-file` and `--log-level` on the command line

**Any YAML key** can be set as `CANUSEEME__<SECTION>__<KEY>`, with `__` between levels.
Values are YAML, so numbers, `true`, `null`, `[lists]` and `{maps}` work:

```bash
CANUSEEME__LLM__CONTEXT_SIZE=4096
CANUSEEME__LLM__MODEL_PATH=models/llm/Qwen3-1.7B-Q8_0.gguf
CANUSEEME__VISION__CAMERA__INDEX=1
CANUSEEME__LISTENER__WAKE_WORDS=[robi, robot]
CANUSEEME__ROBOT__ADAPTER=http
CANUSEEME__ROBOT__OPTIONS__BASE_URL=http://192.168.1.20:9000
```

A misspelled key stops the app with an error instead of being ignored. These variables
apply to both variants, so keep variant-only keys (model paths, `behavior`) out of `.env`
if you switch between them. The scripts use a few plain variables too (`VARIANT`,
`IMAGE_NAME`, `MEM_LIMIT`, `CAMERA_DEVICE`...): see `.env.example`.

| Variable | Default | Meaning |
|---|---|---|
| `VARIANT` | `canuseeme` | `canuseeme` or `canuseeme_mini` (scripts) |
| `CANUSEEME_CONFIG` | `config/<variant>.yaml` | YAML file to load |
| `CANUSEEME_ENV_FILE` | `./.env` | settings file to load |
| `CANUSEEME_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |

## Context

`context/context.txt` is free text about the robot, its home and its people ("Your charging
dock is in the living room", "Ana built you"). It goes into the LLM prompt, and the robot
reads it again whenever the file changes, without a restart. Lines starting with `#` are
ignored. Start from `context/context.example.txt`; `context.txt` is not committed.

| Key | Default | |
|---|---|---|
| `identity.context_path` | `context/context.txt` | `null` = no context |
| `identity.context_max_chars` | `1000` (mini: `400`) | longer text is cut |
| `llm.context_size` | `2048` (mini: `1024`) | tokens the LLM sees at once |

The talking prompt is about 900 tokens without context, plus history and the reply. If you
raise `context_max_chars`, raise `llm.context_size` too (about 110 MB of RAM per 1024 tokens
with Qwen3-1.7B). Facts about people the robot learns by itself go to its memory (`data/`),
not here.

## Scripts

| Script | What it does |
|---|---|
| `./RUN.local.sh` | run on this machine: venv, packages, models, start (`--mini`, `-y`, `--no-install`, `--install-only`) |
| `./BUILD.sh` | build the Docker image (`--mini`, `--ros`, `--platform`, `-t`, `--no-cache`) |
| `./RUN.sh` | start the container (`--mini`, `-f`, `--logs`, `--stop`) |
| `./EXPORT.sh` | push to Docker Hub (`hub`) or save a `.tar.gz` (`tar`) |
| `./TEST.sh` | run the tests (any pytest option) |
| `./CLEAN.sh` | delete caches and build leftovers; `--venv`, `--docker`, `--all`; `--data` and `--models` ask first; `-n` shows what it would delete |
| `scripts/download_models.sh` | download the default models (`normal`, `mini`, `all`) |
| `scripts/enroll_faces.py` | register people from photos in `media/enroll/<name>/` |

All of them read `.env` and accept `--help`.

## Make it yours

Everything is config or a plug-in class referenced by import path (`pkg.module:Class`):

| Change | Where |
|---|---|
| Any setting, without editing YAML | `.env` (`CANUSEEME__SECTION__KEY`) |
| What the robot knows about itself and its home | `context/context.txt` |
| Robot's actions, keywords, limits | `config/actions.yaml` |
| Connection to the locomotion AI | `robot.adapter` (mock/http/ros2) or your class, see `examples/custom_robot.py` |
| Extra safety rules | `safety.policies`, see `examples/custom_policy.py` |
| STT / TTS / LLM engine | `stt.backend`, `tts.backend`, `llm.backend` |
| New kind of movement | `executor: "pkg.module:YourTask"` in actions.yaml |
| Whole behaviour | subclass `canuseeme_core.brain.base.BaseBrain` |

## Tests

```bash
./TEST.sh                # or: pytest
```
