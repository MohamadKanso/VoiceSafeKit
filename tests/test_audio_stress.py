"""Timing gaps, dense redactions and PCM streaming boundaries, without ASR dependencies."""

from __future__ import annotations

import math
import wave
from pathlib import Path

import pytest

from voicesafekit import audio
from voicesafekit.audio import Word, bleep_file, bleep_wav, redact_audio_spans, words_from_dicts

# Power-of-two sample rate keeps the test's frame-to-seconds conversion exact.
RATE = 8192
NONFINITE = (math.nan, math.inf, -math.inf)


def _wav(path: Path, frames: int, width: int = 2, channels: int = 1) -> bytes:
    size = frames * width * channels
    pattern = bytes(range(1, 252))
    raw = (pattern * (size // len(pattern) + 1))[:size]
    with wave.open(str(path), "wb") as writer:
        writer.setparams((channels, width, RATE, frames, "NONE", "not compressed"))
        writer.writeframes(raw)
    return raw


def _read(path: Path) -> bytes:
    with wave.open(str(path), "rb") as reader:
        return reader.readframes(reader.getnframes())


@pytest.mark.parametrize("value", NONFINITE)
def test_nonfinite_padding_and_word_times_are_rejected(value: float) -> None:
    with pytest.raises(ValueError, match="padding"):
        redact_audio_spans([], padding=value)
    for start, end in ((value, 1.0), (0.0, value)):
        with pytest.raises(ValueError, match="finite"):
            words_from_dicts([{"word": "text", "start": start, "end": end}])
        with pytest.raises(ValueError, match="finite"):
            redact_audio_spans([Word("text", start, end)])


@pytest.mark.parametrize("value", NONFINITE)
def test_invalid_wav_inputs_leave_destination_untouched(tmp_path: Path, value: float) -> None:
    src, dst = tmp_path / "call.wav", tmp_path / "review.wav"
    _wav(src, 128)
    dst.write_bytes(b"existing recording")
    for key in ("freq", "fade", "level"):
        with pytest.raises(ValueError):
            bleep_wav(src, dst, [(0, 1)], **{key: value})
        assert dst.read_bytes() == b"existing recording"
    for pair in ((value, 1), (0, value)):
        with pytest.raises(ValueError, match="finite"):
            bleep_wav(src, dst, [(0, 0.01), pair])
        assert dst.read_bytes() == b"existing recording"


def test_untimed_private_word_after_another_untimed_word_covers_the_whole_gap() -> None:
    words = words_from_dicts([
        {"word": "email", "start": 0, "end": 0.2},
        {"word": "is"},
        {"word": "me@example.com"},
        {"word": "thanks", "start": 1.8, "end": 2.3},
    ])
    (span,) = redact_audio_spans(words, padding=0).spans
    assert (span.kind, span.start, span.end) == ("email", 0.2, 1.8)


def test_long_untimed_runs_stop_at_the_nearest_known_timestamp() -> None:
    rows = [
        {"word": "hello", "start": 0.25},
        *([{"word": "gap"}] * 10_000),
        {"word": "middle", "end": 9.25},
        {"word": "next"},
        {"word": "thanks", "start": 10, "end": 11},
    ]
    words = words_from_dicts(iter(rows))
    assert len(words) == len(rows)
    assert all((word.start, word.end) == (0.25, 9.25) for word in words[:-2])
    assert words[-2] == Word("next", 9.25, 10)
    assert words[-1] == Word("thanks", 10, 11)


def test_unbounded_private_word_fails_before_writing_audio(tmp_path: Path) -> None:
    src, dst = tmp_path / "call.wav", tmp_path / "review.wav"
    _wav(src, RATE)
    words = words_from_dicts([
        {"word": "email", "start": 0, "end": 0.25},
        {"word": "me@example.com"},
    ])
    with pytest.raises(ValueError, match="time interval") as exc:
        bleep_file(src, dst, words=words)
    assert "me@example.com" not in str(exc.value)
    assert not dst.exists()
    # No need to reject a harmless untimed closing word.
    assert not redact_audio_spans(words_from_dicts([{"word": "thanks"}])).spans


def test_several_findings_in_one_asr_token_all_contribute_to_the_mask() -> None:
    words = [Word("email me@example.com, PIN 4821", 1, 2), Word(" thanks", 2, 3)]
    (span,) = redact_audio_spans(words, padding=0).spans
    assert (span.kind, span.start, span.end) == ("email+pin", 1, 2)


@pytest.mark.parametrize("mode", ["beep", "silence"])
@pytest.mark.parametrize("cue", ["my card number is", "my number is"])
def test_drifted_digit_edges_overwritten_in_both_channels(
    tmp_path: Path, mode: str, cue: str
) -> None:
    # Speech occupies 1.00–2.80 s. The recognizer starts 530 ms late and
    # finishes 430 ms early. Give two copies opposite PCM data in that region.
    src, dst = tmp_path / "call.wav", tmp_path / "review.wav"
    raw = _wav(src, RATE * 4, channels=2)
    start, stop = RATE * 4, math.ceil(2.8 * RATE) * 4
    words = [Word(cue, 0.1, 0.9), Word(" 9476", 1.53, 1.86),
             Word(" 205", 1.86, 2.37), Word(" thanks", 2.9, 3.5)]
    result = bleep_file(src, dst, words=words, mode=mode)
    (span,) = result.spans
    assert (span.start, span.end) == pytest.approx((0.98, 2.82))
    assert "9476" not in result.safe_transcript and "205" not in result.safe_transcript
    masked = _read(dst)
    left, right = math.floor(span.start * RATE) * 4, math.ceil(span.end * RATE) * 4
    assert masked[:left] == raw[:left] and masked[right:] == raw[right:]
    assert any(masked[start:stop]) == (mode == "beep")
    with wave.open(str(src), "wb") as writer:
        writer.setparams((2, 2, RATE, 4 * RATE, "NONE", "not compressed"))
        writer.writeframes(raw[:start] + bytes(255 - x for x in raw[start:stop]) + raw[stop:])
    bleep_file(src, dst, words=words, mode=mode)
    assert _read(dst) == masked


def test_prompted_digits_use_all_timestamps_even_when_out_of_order() -> None:
    words = [Word("my card number is", 0.0, 0.4), Word(" 9476", 1.4, 1.8),
             Word(" 205", 0.9, 1.6)]
    (span,) = redact_audio_spans(words, padding=0).spans
    assert (span.start, span.end) == (0.9, 1.8)


def test_padded_span_cannot_hide_timestamp_outside_the_recording(tmp_path: Path) -> None:
    src, dst = tmp_path / "call.wav", tmp_path / "review.wav"
    _wav(src, RATE)
    # The second word starts beyond the end, although its padded interval
    # overlaps the file and merges with a correctly timed private detail.
    words = [Word("a@example.com", 0, 0.8), Word(" b@example.org", 1.1, 1.5)]
    result = redact_audio_spans(words)
    assert len(result.spans) == 1
    with pytest.raises(ValueError, match="outside the recording"):
        bleep_wav(src, dst, result)
    assert not dst.exists()


def test_thousand_split_emails_map_to_exact_frames(tmp_path: Path) -> None:
    count = 1000
    words = (
        word
        for i in range(count)
        for word in (
            Word(" ok", i, i + 0.125),
            Word(" ", i, i + 0.125),
            Word(f" user{i}", i + 0.125, i + 0.25),
            Word("@example.com", i + 0.25, i + 0.375),
            Word("!", i + 0.375, i + 0.5),
        )
    )
    result = redact_audio_spans(words, padding=0)
    assert len(result.spans) == count
    assert result.safe_transcript.count("[email removed]") == count
    assert [(s.start, s.end) for s in result.spans] == [
        (i + 0.125, i + 0.375) for i in range(count)
    ]
    src, dst = tmp_path / "call.wav", tmp_path / "review.wav"
    expected = bytearray(_wav(src, RATE * count, width=1))
    for i in range(count):
        start = i * RATE + RATE // 8
        expected[start : start + RATE // 4] = b"\x80" * (RATE // 4)
    bleep_wav(src, dst, reversed(result.spans), mode="silence")
    assert _read(dst) == expected


@pytest.mark.parametrize("width", [1, 2, 3, 4])
def test_stereo_silence_at_and_across_chunk_boundaries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, width: int
) -> None:
    monkeypatch.setattr(audio, "_CHUNK_FRAMES", 64)
    src, dst = tmp_path / "call.wav", tmp_path / "review.wav"
    expected = bytearray(_wav(src, 529, width=width, channels=2))
    # Overlapping and touching spans, aligned ends, a clean chunk and a partial tail.
    raw = [(128, 193), (0, 64), (190, 256), (256, 315), (447.5, 449.5), (528, 900)]
    merged = [(0, 64), (128, 315), (447, 450), (528, 529)]
    applied = bleep_wav(src, dst, ((s / RATE, e / RATE) for s, e in raw), mode="silence")
    assert applied == tuple((s / RATE, e / RATE) for s, e in merged)
    frame = 2 * width
    silence = b"\x80" if width == 1 else b"\x00"
    for start, end in merged:
        expected[start * frame : end * frame] = silence * ((end - start) * frame)
    assert _read(dst) == expected


def test_beep_phase_and_fade_are_independent_of_chunk_size(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src = tmp_path / "call.wav"
    _wav(src, 2049, width=3, channels=2)
    outputs = []
    for size in (4096, 31):
        monkeypatch.setattr(audio, "_CHUNK_FRAMES", size)
        dst = tmp_path / f"review-{size}.wav"
        bleep_wav(src, dst, [(0.003, 0.088), (0.125, 0.2)], freq=933)
        outputs.append(_read(dst))
    assert outputs[0] == outputs[1] != _read(src)


def test_short_zero_duration_digits_are_bounded_inside_one_sensitive_number():
    words = [
        Word("My card number is", 0, 1), Word("9,", 1, 1.2),
        Word("4,", 1.23, 1.23), Word("7,", 1.35, 1.35), Word("6,", 1.4, 1.6),
        Word("2,", 1.65, 1.75), Word("0,", 1.8, 1.9), Word("5.", 2.0, 2.2),
        Word("My mail is", 2.25, 3), Word("cedar73gml", 3, 4), Word(".com.", 4, 4.5),
    ]
    result = redact_audio_spans(words, padding=0)
    assert [(s.start, s.end) for s in result.spans] == [(1, 2.2), (3, 4.5)]
    assert result.safe_transcript == (
        "My card number is [partial card reference removed]. My mail is [email removed]."
    )


@pytest.mark.parametrize("index,point", [(0, 1), (1, 0), (1, 3), (2, 2)])
def test_private_point_must_be_bounded_by_its_own_finding(index, point):
    words = [Word("947", 1, 1.2), Word("62", 1.3, 1.5), Word("05", 1.6, 2)]
    words[index] = Word(words[index].text, point, point)
    with pytest.raises(ValueError, match="time interval"):
        redact_audio_spans([Word("My number is", 0, 1), *words, Word("thanks", 2, 3)])
