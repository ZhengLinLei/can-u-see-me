# Robot image (no ROS). Use ./BUILD.sh (reads .env); by hand, from the repo root:
#   docker build -f docker/Dockerfile --build-arg VARIANT=canuseeme -t canuseeme .
#   docker build -f docker/Dockerfile --build-arg VARIANT=canuseeme_mini -t canuseeme-mini .
ARG PYTHON_VERSION=3.11

# --- build: compiles llama.cpp / whisper.cpp wheels, then thrown away -------
FROM python:${PYTHON_VERSION}-slim-bookworm AS build
ARG VARIANT=canuseeme
RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential cmake git \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY pyproject.toml README.md ./
COPY src ./src
# GGML_NATIVE=OFF keeps the wheel portable across ARM boards of the same family.
ENV CMAKE_ARGS="-DGGML_NATIVE=OFF"
RUN EXTRAS=$([ "$VARIANT" = "canuseeme_mini" ] && echo mini || echo normal) \
 && pip wheel --no-cache-dir --wheel-dir /wheels ".[${EXTRAS}]"

# --- runtime: only shared libraries + wheels ---------------------------------
FROM python:${PYTHON_VERSION}-slim-bookworm
ARG VARIANT=canuseeme
RUN apt-get update \
 && apt-get install -y --no-install-recommends libportaudio2 libgomp1 libglib2.0-0 espeak-ng \
 && rm -rf /var/lib/apt/lists/*
COPY --from=build /wheels /wheels
RUN pip install --no-cache-dir --no-index --find-links=/wheels /wheels/*.whl && rm -rf /wheels

WORKDIR /app
COPY config ./config
COPY db ./db
COPY context/context.example.txt ./context/
# models/, data/ and context/ are mounted at runtime (RUN.sh, deploy/docker-compose.yml)

ENV PYTHONUNBUFFERED=1 \
    VARIANT=${VARIANT} \
    CANUSEEME_CONFIG=/app/config/${VARIANT}.yaml
CMD ["sh", "-c", "exec python -m ${VARIANT}"]
