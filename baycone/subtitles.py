"""Selection of text subtitles and their conversion to UTF-8."""

import logging
from dataclasses import dataclass
from pathlib import Path

from charset_normalizer import from_bytes

from baycone.audio import normalize_language
from baycone.settings import EncodingSettings
from baycone.languages import ALPHA_3_TO_ALPHA_2

log = logging.getLogger(__name__)

# Bitmap subtitles (PGS, VobSub, DVB) cannot be converted to SRT
TEXT_SUBTITLE_CODECS = {"subrip", "srt", "ass", "ssa", "mov_text", "webvtt", "text"}
SRT_CODECS = {"subrip", "srt"}

# ffprobe disposition -> its part of the file name. Jellyfin knows `forced`, `sdh` and `cc` as flags and shows the rest
# as the title; its `hi` flag is avoided, it also means Hindi
SUBTITLE_FLAGS: dict[str, str] = {
    "forced": "forced",
    "hearing_impaired": "sdh",
    "captions": "cc",
    "comment": "commentary",
    "descriptions": "descriptions",
    "visual_impaired": "descriptions",
    "karaoke": "karaoke",
    "lyrics": "lyrics",
}


@dataclass
class SubtitleStream:
    """A probed subtitle stream; `flags` tell its kind (`forced`, `sdh`, ...), empty for regular subtitles."""

    index: int  # Position among the subtitle streams only, used as `0:s:{index}`
    codec: str = ""
    lang: str = ""
    flags: tuple[str, ...] = ()


def select_subtitle_streams(streams: list[SubtitleStream], settings: EncodingSettings) -> list[SubtitleStream]:
    """
    Selects the subtitles to extract.

    :param streams: probed subtitle streams
    :param settings: `target_subtitle_languages` decides the selection
    :return: every text stream of each language, in that order; languages without one are skipped
    """
    candidates = [s for s in streams if s.codec in TEXT_SUBTITLE_CODECS]
    languages = dict.fromkeys(normalize_language(lang) for lang in settings.target_subtitle_languages)
    return [s for language in languages for s in candidates if s.lang == language]


def subtitle_flags(disposition: dict[str, int]) -> tuple[str, ...]:
    """
    Tells the kind of subtitles.

    :param disposition: the stream's ffprobe `disposition`
    :return: its `SUBTITLE_FLAGS`, empty for regular subtitles
    """
    return tuple(dict.fromkeys(flag for name, flag in SUBTITLE_FLAGS.items() if disposition.get(name)))


def language_suffix(lang: str) -> str:
    """
    Gives the language code used in subtitle file names.

    :param lang: ISO 639-2/T code
    :return: the ISO 639-1 code where the language has one, otherwise `lang`
    """
    return ALPHA_3_TO_ALPHA_2.get(lang, lang)


def ensure_utf8(path: Path) -> None:
    """
    Converts subtitles to UTF-8 in place: ffmpeg passes text subtitles through in their legacy codepage.

    :param path: the subtitle file, left as is when its encoding is unknown
    """
    data = path.read_bytes()
    best = from_bytes(data).best()
    if best is None:
        log.warning(f"Unknown encoding of subtitles '{path}', left as is")
        return
    if best.encoding in ("ascii", "utf_8") and not best.bom:
        return
    path.write_text(str(best), encoding="utf-8")
    log.info(f"Subtitles '{path.name}' converted from {best.encoding} to UTF-8")
