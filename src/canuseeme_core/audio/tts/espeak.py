"""eSpeak NG (apt install espeak-ng). Robotic voice, ~5 MB RAM.

options:
  voice: es        # espeak-ng -v
  speed: 160       # words per minute
"""

import subprocess

from canuseeme_core.audio.tts.base import TextToSpeech


class EspeakTTS(TextToSpeech):
    def speak(self, text: str) -> None:
        if not text.strip():
            return
        options = self.tts_config.options
        subprocess.run(
            ["espeak-ng", "-v", str(options.get("voice", "es")), "-s", str(options.get("speed", 160)), text],
            check=False,
        )
