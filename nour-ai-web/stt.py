"""Speech to text on this computer with faster-whisper, so recordings are not sent anywhere. Audio is never saved."""

import importlib.util
import io
import os
import threading

_model = None
_lock = threading.Lock()


def available():
	return os.environ.get('NOUR_WHISPER', 'small') != 'off' and importlib.util.find_spec('faster_whisper') is not None


def transcribe(audio: bytes, language: str) -> str:
	global _model
	with _lock:
		if _model is None:
			from faster_whisper import WhisperModel

			# Downloaded once from Hugging Face, then read from the local cache.
			_model = WhisperModel(os.environ.get('NOUR_WHISPER', 'small'), device='cpu', compute_type='int8')
		segments, _ = _model.transcribe(
			io.BytesIO(audio), language=language if language in ('ar', 'fr', 'en') else None, vad_filter=True
		)
		return ' '.join(segment.text.strip() for segment in segments).strip()
