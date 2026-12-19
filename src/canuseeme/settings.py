"""The `behavior:` section of config/canuseeme.yaml."""

from dataclasses import dataclass, field


def _default_examples() -> list[dict[str, str]]:
    # Few-shot examples, in the robot's language ({name} = identity.name). Small models copy the style of
    # these much more reliably than they follow abstract rules.
    return [
        {"situation": "WORLD: nothing", "person": "hola, ¿cómo te llamas?", "say": "¡Hola! Me llamo {name}."},
        {
            "situation": 'WORLD: cup (id "cup_1", ~0.8 m, 20° to the left); apple (id "apple_1", ~1.2 m, straight ahead)',
            "person": "¿qué ves?",
            "say": "Veo una taza a mi izquierda y una manzana delante de mí.",
        },
        {
            "situation": 'WORLD: cup (id "cup_1", ~0.8 m, 20° to the left)',
            "person": "¿a qué distancia está la taza?",
            "say": "La taza está a unos 80 centímetros, a mi izquierda.",
        },
        {"situation": "WORLD: nothing", "person": "cuéntame un chiste", "say": "¿Qué hace una abeja en el gimnasio? ¡Zum-ba!"},
    ]


def _default_confirmations() -> dict[str, list[str]]:
    # What the robot says when it starts a clear order, without asking the LLM.
    # Key lookup: "<action>.<direction>", then "<action>.<person|object>", then
    # "<action>", then "default". One phrase is picked at random (never the same
    # twice in a row). Placeholders: {target} {direction} {distance_cm} {angle}.
    return {
        "stop": ["Vale, me paro.", "Me detengo."],
        "move": ["Voy {direction}.", "¡Hecho, me muevo {direction}!"],
        "turn": ["Giro {direction}.", "¡Girando {direction}!"],
        "turn.around": ["¡Media vuelta!", "Me doy la vuelta."],
        "go_to": ["¡Voy hacia {target}!", "Vale, voy hacia {target}."],
        "look_at.person": ["Miro a {target}.", "Ahora miro a {target}."],
        "look_at.object": ["Miro {target}.", "Ya miro {target}."],
        "sit": ["Me siento.", "Vale, me siento."],
        "stand": ["¡Arriba!", "Me levanto."],
        "wave": ["¡Hola!", "¡Saludos!"],
        "dance": ["¡A bailar!", "¡Allá va mi baile!"],
        "nod": ["Sí, sí."],
        "shake_head": ["No, no."],
        "default": ["¡Hecho!", "Vale."],
    }


def _default_denials() -> dict[str, list[str]]:
    # What the robot says when safety denies a clear order, keyed by reason
    # (see canuseeme_core/safety/reasons.py). Reasons without a template are
    # explained by the LLM. Placeholders: {asked} (what the person asked for),
    # {target}, {direction}.
    return {
        "target_not_found": ["No veo {asked} por aquí.", "Lo siento, no encuentro {asked}."],
        "obstacle": ["No puedo, hay algo en medio.", "Hay un obstáculo, mejor no me muevo."],
        "sensor_unavailable": ["Ahora mismo no puedo moverme con seguridad.", "Mis sensores no responden, no me muevo."],
        "rate_limited": ["Dame un momento, llevo muchas órdenes seguidas."],
        "repeated_action": ["Eso ya lo he hecho varias veces, mejor paro un poco."],
    }


def _default_words() -> dict[str, str]:
    # How params and pseudo-targets are said inside confirmations.
    return {
        "forward": "hacia adelante",
        "backward": "hacia atrás",
        "left": "a la izquierda",
        "right": "a la derecha",
        "around": "media vuelta",
        "unknown_person": "ti",
        "unknown_object": "eso",
    }


def _default_object_names() -> dict[str, str]:
    # Detector label -> how to say it, with its article (gender matters in Spanish).
    return {
        "person": "la persona",
        "apple": "la manzana",
        "orange": "la naranja",
        "banana": "el plátano",
        "cup": "la taza",
        "bowl": "el cuenco",
        "bottle": "la botella",
        "sports ball": "la pelota",
        "book": "el libro",
        "cell phone": "el móvil",
        "laptop": "el portátil",
        "chair": "la silla",
        "couch": "el sofá",
        "teddy bear": "el peluche",
        "backpack": "la mochila",
        "dog": "el perro",
        "cat": "el gato",
        "tv": "la tele",
        "remote": "el mando",
    }


@dataclass
class TalkerSettings:
    fallback_reply: str = "Perdona, no te he entendido bien."
    stop_reply: str | None = "Vale, me paro."
    max_history_turns: int = 6
    max_replans: int = 1  # alternative actions the LLM may try after a failure, per order
    announce_success: bool = False  # speak when an action finishes well
    repetition_similarity: float = 0.9  # 0-1; above this a reply counts as repeated
    summarize_on_idle: bool = True
    examples: list[dict[str, str]] = field(default_factory=_default_examples)  # situation / person / say
    confirmations: dict[str, list[str]] = field(default_factory=_default_confirmations)
    denials: dict[str, list[str]] = field(default_factory=_default_denials)
    words: dict[str, str] = field(default_factory=_default_words)
    object_names: dict[str, str] = field(default_factory=_default_object_names)
