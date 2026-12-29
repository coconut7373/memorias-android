"""Fail-safe Kivy SoundLoader wrapper for SFX and looping zone ambience."""

from pathlib import Path

try:
    from kivy.core.audio import SoundLoader
except Exception:  # pragma: no cover - Kivy may be absent in headless/test runs
    SoundLoader = None

_AUDIO_DIR = Path(__file__).resolve().parent / "assets" / "audio"
_sfx_enabled = True
_music_enabled = True
_sfx_cache: dict[str, object | None] = {}
_music_cache: dict[str, object | None] = {}
_current_zone: str | None = None
_current_music: object | None = None


def _resolve_path(name: str, *, ambient: bool = False) -> Path | None:
    stem = str(name).strip().lower()
    if stem.endswith(".wav"):
        stem = stem[:-4]
    candidates = [stem]
    if ambient and not stem.startswith("amb_"):
        candidates.insert(0, f"amb_{stem}")
    for cand in candidates:
        path = _AUDIO_DIR / f"{cand}.wav"
        if path.is_file():
            return path
    return None


def _load_sound(path: Path) -> object | None:
    if SoundLoader is None:
        return None
    try:
        return SoundLoader.load(str(path))
    except Exception:
        return None


def play_sfx(name: str) -> bool:
    if not _sfx_enabled or SoundLoader is None:
        return False
    try:
        key = str(name).strip().lower()
        if key not in _sfx_cache:
            path = _resolve_path(key, ambient=False)
            _sfx_cache[key] = _load_sound(path) if path else None
        snd = _sfx_cache.get(key)
        if snd is None:
            return False
        snd.stop()
        snd.volume = 0.65
        snd.play()
        return True
    except Exception:
        return False


def play_zone_music(zone_id: str) -> bool:
    global _current_zone, _current_music
    try:
        key = str(zone_id).strip().lower()
        if key == _current_zone and _current_music is not None:
            if _music_enabled and getattr(_current_music, "state", None) != "play":
                _current_music.play()
            return _music_enabled

        _stop_current_music()
        _current_zone = key
        if not _music_enabled or SoundLoader is None:
            return False

        if key not in _music_cache:
            path = _resolve_path(key, ambient=True)
            _music_cache[key] = _load_sound(path) if path else None
        snd = _music_cache.get(key)
        if snd is None:
            return False
        snd.loop = True
        snd.volume = 0.40
        snd.play()
        _current_music = snd
        return True
    except Exception:
        return False


def _stop_current_music() -> None:
    global _current_music
    if _current_music is None:
        return
    try:
        _current_music.stop()
    except Exception:
        pass
    _current_music = None


def set_sfx_enabled(enabled: bool) -> None:
    global _sfx_enabled
    try:
        _sfx_enabled = bool(enabled)
        if not _sfx_enabled:
            for snd in _sfx_cache.values():
                if snd is not None:
                    try:
                        snd.stop()
                    except Exception:
                        pass
    except Exception:
        pass


def set_music_enabled(enabled: bool) -> None:
    global _music_enabled
    try:
        _music_enabled = bool(enabled)
        if not _music_enabled:
            _stop_current_music()
        elif _current_zone is not None:
            zone = _current_zone
            play_zone_music(zone)
    except Exception:
        pass


def stop_all() -> None:
    try:
        _stop_current_music()
        for snd in _sfx_cache.values():
            if snd is not None:
                try:
                    snd.stop()
                except Exception:
                    pass
    except Exception:
        pass
