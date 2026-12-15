"""Optional TTS -> STT audio round-trip for 2 scenarios only.

Kept optional so the core text-first CallTester works without audio libraries.
To use live audio round-trips, install optional packages:
  pip install gTTS SpeechRecognition pydub
"""

from pathlib import Path
import tempfile
from typing import Callable


AUDIO_ALLOWED_SCENARIOS = ("impatient_caller", "tanglish_speaker")


class AudioUnavailableError(RuntimeError):
    """Raised when optional TTS/STT dependencies are not installed."""


def ensure_audio_allowed(scenario_id: str) -> None:
    """Enforce scope rule: audio mode is only enabled for 2 scenarios."""
    if scenario_id not in AUDIO_ALLOWED_SCENARIOS:
        raise ValueError(
            f"Audio mode is restricted to {AUDIO_ALLOWED_SCENARIOS}, got '{scenario_id}'."
        )


def round_trip_audio(
    text: str,
    lang: str = "en",
    tts_fn: Callable[[str, Path, str], None] | None = None,
    stt_fn: Callable[[Path, str], str] | None = None,
) -> str:
    """Convert text to audio (TTS) and transcribe it back (STT) to test speech noise."""
    tts = tts_fn or _default_tts
    stt = stt_fn or _default_stt

    with tempfile.TemporaryDirectory() as tmp_dir:
        audio_path = Path(tmp_dir) / "utterance.mp3"
        tts(text, audio_path, lang)
        return stt(audio_path, lang)


def _default_tts(text: str, out_path: Path, lang: str) -> None:
    try:
        from gtts import gTTS
    except ImportError as exc:
        raise AudioUnavailableError(
            "gTTS is not installed. Run: pip install gTTS SpeechRecognition"
        ) from exc

    tts_lang = "ta" if lang == "tamil" else "en"
    gTTS(text=text, lang=tts_lang).save(str(out_path))


def _default_stt(audio_path: Path, lang: str) -> str:
    try:
        import speech_recognition as sr
    except ImportError as exc:
        raise AudioUnavailableError(
            "SpeechRecognition is not installed. Run: pip install gTTS SpeechRecognition"
        ) from exc

    recognizer = sr.Recognizer()
    with sr.AudioFile(str(audio_path)) as source:
        audio_data = recognizer.record(source)
    return recognizer.recognize_google(audio_data)
