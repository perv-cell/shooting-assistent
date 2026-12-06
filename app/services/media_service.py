from __future__ import annotations

import shutil
import uuid
import wave
from pathlib import Path
from typing import Optional

from app.config import MEDIA_DIR


def store_photo(source: str | Path, subdir: str = "photos") -> tuple[Path, str]:
    source = Path(source)
    dest_dir = MEDIA_DIR / subdir
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{uuid.uuid4().hex}{source.suffix.lower() or '.jpg'}"
    shutil.copy2(source, dest)
    return dest, source.name


def store_target_photo(source: str | Path) -> tuple[Path, str]:
    return store_photo(source, subdir="targets")


class VoiceRecorder:
    """Простая запись WAV через sounddevice. Если устройства нет — ошибка с понятным текстом."""

    def __init__(self, samplerate: int = 44100, channels: int = 1) -> None:
        self.samplerate = samplerate
        self.channels = channels
        self._recording = False
        self._frames: list = []
        self._stream = None
        self._sd = None

    def _ensure_sd(self):
        if self._sd is None:
            import sounddevice as sd

            self._sd = sd
        return self._sd

    @property
    def is_recording(self) -> bool:
        return self._recording

    def start(self) -> None:
        sd = self._ensure_sd()
        self._frames = []
        self._recording = True

        def callback(indata, frames, time, status):  # noqa: ARG001
            if self._recording:
                self._frames.append(indata.copy())

        self._stream = sd.InputStream(
            samplerate=self.samplerate,
            channels=self.channels,
            callback=callback,
        )
        self._stream.start()

    def stop(self) -> Optional[Path]:
        if not self._recording:
            return None
        self._recording = False
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None

        if not self._frames:
            return None

        import numpy as np

        audio = np.concatenate(self._frames, axis=0)
        dest_dir = MEDIA_DIR / "audio"
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"{uuid.uuid4().hex}.wav"

        # float32 → int16 PCM
        pcm = np.int16(np.clip(audio, -1.0, 1.0) * 32767)
        with wave.open(str(dest), "wb") as wf:
            wf.setnchannels(self.channels)
            wf.setsampwidth(2)
            wf.setframerate(self.samplerate)
            wf.writeframes(pcm.tobytes())
        return dest
