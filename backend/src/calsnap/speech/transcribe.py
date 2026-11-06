"""ASR: GigaAM v3 (русский) + faster-whisper (фолбэк и английский).

Почему так (research ASR, docs/17):

- GigaAM v3 e2e RNNT через onnx-asr int8: WER 7,9% на русском,
  2,2 CPU-секунды на минуту звука, 521 МБ RAM, offline, $0;
- faster-whisper small int8: WER 14,2%, но поддерживает другой язык
  и служит фолбэком (14,2 CPU-сек/мин, 922 МБ);
- облачные ASR отсечены гео: Groq 403 из РФ, РФ нет в списке OpenAI,
  данных по Беларуси нет.

Оговорка: замеров на Ampere A1 ARM нет (гипотеза для бенчмарка на
реальном сервере, п.3 плана docs/17).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass


@dataclass(frozen=True)
class Transcription:
    text: str
    engine: str          # gigaam | whisper
    language: str
    duration_sec: float


class TranscriptionError(RuntimeError):
    pass


def convert_ogg_to_wav(ogg_bytes: bytes, sample_rate: int = 16000) -> bytes:
    """Telegram присылает .oga (opus); ASR-движки хотят 16 кГц моно PCM."""
    if not shutil.which("ffmpeg"):
        raise TranscriptionError("ffmpeg is not installed in container")
    with tempfile.NamedTemporaryFile(suffix=".oga", delete=False) as src:
        src.write(ogg_bytes)
        src_path = src.name
    dst_path = src_path.replace(".oga", ".wav")
    try:
        result = subprocess.run(
            ["ffmpeg", "-y", "-i", src_path, "-ar", str(sample_rate),
             "-ac", "1", dst_path],
            capture_output=True, timeout=120,
        )
        if result.returncode != 0:
            raise TranscriptionError(f"ffmpeg failed: {result.stderr[:120]}")
        with open(dst_path, "rb") as fh:
            return fh.read()
    finally:
        for path in (src_path, dst_path):
            try:
                os.unlink(path)
            except OSError:
                pass


def read_pcm_float32(wav_bytes: bytes):
    """16 кГц моно PCM float32 numpy (GigaAM требует именно float32)."""
    try:
        import numpy as np
        import soundfile as sf
    except ImportError as exc:
        raise TranscriptionError(
            "numpy/soundfile are not installed") from exc
    import io

    data, rate = sf.read(io.BytesIO(wav_bytes), dtype="float32")
    if rate != 16000:
        raise TranscriptionError("wav must be 16 kHz after ffmpeg")
    return np.asarray(data, dtype="float32")


class GigaAMTranscriber:
    """Русский язык, onnx-asr int8. Один язык, быстрый и лёгкий."""

    def __init__(self, model_name: str = "gigaam-v3-rnnt") -> None:
        self.model_name = os.getenv("ASR_GIGAAM_MODEL", model_name)
        self._model = None

    def _load(self):
        if self._model is None:
            try:
                from onnx_asr import load_model
            except ImportError as exc:
                raise TranscriptionError(
                    "onnx-asr is not installed") from exc
            self._model = load_model(self.model_name)
        return self._model

    def transcribe(self, ogg_bytes: bytes, language: str = "ru") -> Transcription:
        import time

        wav = convert_ogg_to_wav(ogg_bytes)
        audio = read_pcm_float32(wav)
        if audio.size == 0:
            raise TranscriptionError("empty audio")
        started = time.perf_counter()
        model = self._load()
        text = str(model.recognize(audio, language="ru")).strip()
        return Transcription(
            text=text,
            engine="gigaam",
            language="ru",
            duration_sec=float(getattr(model, "audio_duration", 0.0)) or
            time.perf_counter() - started,
        )


class FasterWhisperTranscriber:
    """Фолбэк и английский: faster-whisper small int8."""

    def __init__(self, model_size: str = "small",
                 device: str = "cpu", compute_type: str = "int8") -> None:
        self.model_size = os.getenv("ASR_MODEL_SIZE", model_size)
        self.device = os.getenv("ASR_DEVICE", device)
        self.compute_type = os.getenv("ASR_COMPUTE_TYPE", compute_type)
        self._model = None

    def _load(self):
        if self._model is None:
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:
                raise TranscriptionError(
                    "faster-whisper is not installed") from exc
            self._model = WhisperModel(
                self.model_size, device=self.device,
                compute_type=self.compute_type)
        return self._model

    def transcribe(self, ogg_bytes: bytes, language: str = "ru") -> Transcription:
        wav = convert_ogg_to_wav(ogg_bytes)
        model = self._load()
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp.write(wav)
            wav_path = tmp.name
        try:
            segments, info = model.transcribe(
                wav_path, language=None if language == "auto" else language,
                vad_filter=True)
            text = " ".join(segment.text.strip() for segment in segments)
            return Transcription(
                text=text.strip(),
                engine="whisper",
                language=getattr(info, "language", language),
                duration_sec=float(getattr(info, "duration", 0.0)),
            )
        finally:
            try:
                os.unlink(wav_path)
            except OSError:
                pass


class RouterTranscriber:
    """Выбор движка: ru -> GigaAM, en/auto -> whisper, фолбэк при ошибке."""

    def __init__(self) -> None:
        self.gigaam = GigaAMTranscriber()
        self.whisper = FasterWhisperTranscriber()

    def transcribe(self, ogg_bytes: bytes, language: str = "ru") -> Transcription:
        try:
            if language in ("ru",):
                return self.gigaam.transcribe(ogg_bytes, "ru")
        except TranscriptionError:
            pass
        return self.whisper.transcribe(ogg_bytes, language)


def transcriber() -> RouterTranscriber:
    return RouterTranscriber()
