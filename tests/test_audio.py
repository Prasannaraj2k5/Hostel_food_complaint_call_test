"""Offline tests for optional audio mode restrictions and round-trip wiring."""

import pytest

from runner.audio import AUDIO_ALLOWED_SCENARIOS, ensure_audio_allowed, round_trip_audio


def test_audio_allowed_only_for_two_scenarios():
    assert len(AUDIO_ALLOWED_SCENARIOS) == 2
    for sid in AUDIO_ALLOWED_SCENARIOS:
        ensure_audio_allowed(sid)

    with pytest.raises(ValueError):
        ensure_audio_allowed("off_topic_adversarial")


def test_audio_round_trip_with_injected_tts_and_stt():
    def fake_tts(text, out_path, lang):
        out_path.write_bytes(b"fake-audio")

    def fake_stt(audio_path, lang):
        assert audio_path.exists()
        return "transcribed: " + lang

    result = round_trip_audio("Hello", lang="en", tts_fn=fake_tts, stt_fn=fake_stt)
    assert result == "transcribed: en"
