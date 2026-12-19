"""Listener thread: microphone -> VAD -> STT -> filters -> brain events.

Filters, in order:
  1. Ignored while the robot speaks (no talking to itself).
  2. Known STT hallucinations ("Subtítulos realizados por...").
  3. Stop words: the robot stops HERE, without waiting for the brain or the LLM.
  4. Wake word, if required (skipped during an ongoing conversation).
"""

import logging
import queue
import threading
import time
from collections.abc import Callable, Iterator

import numpy as np

from canuseeme_core.audio.microphone import Microphone
from canuseeme_core.audio.stt import create_stt
from canuseeme_core.audio.vad import VoiceActivityDetector
from canuseeme_core.config import Config
from canuseeme_core.events import Idle, StopRequested, Utterance
from canuseeme_core.text import PhraseMatcher, fold, normalize

log = logging.getLogger(__name__)

# Whisper invents these on silence/noise (learned from subtitled videos).
STT_HALLUCINATION_MARKERS = ["amara.org", "subtitulos realizados por", "gracias por ver el video"]
STT_HALLUCINATIONS_EXACT = ["gracias", "suscribete", "musica", "adios"]


class Listener:
    def __init__(
        self,
        config: Config,
        events: "queue.Queue[object]",
        speaking: threading.Event,
        on_stop: Callable[[], None],
    ):
        self._config = config
        self._events = events
        self._speaking = speaking
        self._on_stop = on_stop
        self._mic = Microphone(config.audio)
        self._vad = VoiceActivityDetector(config.vad, config.audio)
        self._stt = create_stt(config.stt)
        self._stop_words = PhraseMatcher(config.listener.stop_words)
        self._wake_words = PhraseMatcher(config.listener.wake_words)
        self._ignored = {normalize(p) for p in [*STT_HALLUCINATIONS_EXACT, *config.listener.ignore_phrases]}
        self._markers = [normalize(m) for m in STT_HALLUCINATION_MARKERS]
        self._halt = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_interaction = 0.0

    def start(self) -> None:
        self._mic.start()
        self._thread = threading.Thread(target=self._run, name="listener", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._halt.set()
        if self._thread is not None:
            self._thread.join(timeout=3)
        self._mic.stop()

    def _frames(self) -> Iterator[np.ndarray]:
        was_speaking = False
        for frame in self._mic.frames(self._halt):
            if self._speaking.is_set():
                was_speaking = True
                continue
            if was_speaking:  # start clean after the robot talked
                was_speaking = False
                self._vad.reset()
                self._last_interaction = time.monotonic()
            yield frame

    def _run(self) -> None:
        try:
            for audio in self._vad.utterances(self._frames()):
                if audio is None:
                    self._events.put(Idle(time.time()))
                    continue
                log.debug(
                    "speech: %.1f s, peak %.2f", len(audio) / self._config.audio.sample_rate, float(np.abs(audio).max())
                )
                self._handle(self._stt.transcribe(audio, self._config.audio.sample_rate).strip())
        except Exception:
            log.exception("listener crashed")

    def _handle(self, text: str) -> None:
        normalized = normalize(text)
        if not normalized or normalized in self._ignored or any(m in normalized for m in self._markers):
            log.debug("dropped (empty or a known STT hallucination): %r", text)
            return
        log.info("heard: %s", text)

        if self._is_stop(normalized):
            self._on_stop()
            self._last_interaction = time.monotonic()
            self._events.put(StopRequested(text, time.time()))
            return

        cfg = self._config.listener
        in_conversation = time.monotonic() - self._last_interaction <= cfg.conversation_window_s
        if cfg.require_wake_word and not in_conversation and not self._wake_words.matches(text):
            log.debug("ignored (no wake word): %s", text)
            return

        self._last_interaction = time.monotonic()
        self._events.put(Utterance(text, time.time()))

    def _is_stop(self, normalized: str) -> bool:
        found = self._stop_words.search(normalized)
        if found is None:
            return False
        words = normalized.split()
        return fold(normalized).startswith(found) or len(words) <= self._config.listener.stop_max_words
