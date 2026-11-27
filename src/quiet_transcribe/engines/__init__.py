from collections.abc import Callable

from .base import Engine
from .faster_whisper import FasterWhisperEngine
from .groq import GroqEngine
from .tone import ToneEngine
from .vosk import VoskEngine

_factories: dict[str, Callable[..., Engine]] = {}


def register_engine(name: str, factory: Callable[..., Engine]) -> None:
    """Register a factory under the given engine name."""
    _factories[name] = factory


def get_engine(name: str, **options) -> Engine:
    """Create the named engine with the given options."""
    try:
        factory = _factories[name]
    except KeyError:
        names = ", ".join(available_engines())
        raise KeyError(f"Unknown engine {name!r}. Available engines: {names}") from None
    return factory(**options)


def available_engines() -> list[str]:
    """Return registered engine names in alphabetical order."""
    return sorted(_factories)


def _openai_compat(**options) -> Engine:
    """Load the compatible API engine only when selected."""
    from .openai_compat import OpenAICompatEngine

    return OpenAICompatEngine(**options)


register_engine("faster-whisper", FasterWhisperEngine)
register_engine("groq", GroqEngine)
register_engine("vosk", VoskEngine)
register_engine("t-one", ToneEngine)
register_engine("openai-compat", _openai_compat)
