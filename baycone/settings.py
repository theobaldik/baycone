"""Encoding settings and the ffmpeg binaries to run."""

import logging
from copy import deepcopy
from dataclasses import asdict, dataclass, field, fields

log = logging.getLogger(__name__)

# A single ISO 639-2 code each, empty for none
LANGUAGE_KEYS: tuple[str, ...] = ("undefined_audio_language", "undefined_subtitle_language")


def _validate(key: str, value: object, default: object) -> None:
    """A value has to be of its default's kind; a wrong one would only blow up later, mid-run."""
    if isinstance(default, bool):
        valid = isinstance(value, bool)
    elif isinstance(default, (int, float)):
        valid = isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0
    elif isinstance(default, list):
        valid = isinstance(value, list) and all(isinstance(item, str) for item in value)
    else:
        valid = isinstance(value, type(default))
    # A name like 'english' would otherwise tag every such track with it
    if valid and key in LANGUAGE_KEYS:
        valid = value == "" or (len(value.strip()) == 3 and value.strip().isalpha())

    if not valid:
        raise ValueError(f"Invalid value {value!r} for configuration key '{key}'")


class Serializable:
    """Dict round trip of a settings dataclass."""

    def from_dict(self, data: dict) -> None:
        """
        Sets the fields named in `data`; unknown keys are logged and ignored.

        :param data: field name -> value
        :raises ValueError: when `data` is not a mapping, or a value's type differs from the default's
        """
        if not isinstance(data, dict):
            raise ValueError(f"Expected a mapping of configuration keys, got {data!r}")

        names = {f.name for f in fields(self)}
        for key, value in data.items():
            if key in names:
                _validate(key, value, getattr(self, key))
                setattr(self, key, deepcopy(value))
            else:
                log.warning(f"Unknown configuration key '{key}' ignored")

    def to_dict(self) -> dict:
        """
        Converts the fields to a dict.

        :return: field name -> value
        """
        return asdict(self)


@dataclass(frozen=True)
class FFmpegTools:
    """
    The ffmpeg and ffprobe binaries to run.

    :param ffmpeg: name or path of ffmpeg
    :param ffprobe: name or path of ffprobe
    """

    ffmpeg: str = "ffmpeg"
    ffprobe: str = "ffprobe"


@dataclass
class EncodingSettings(Serializable):
    """
    What a file is turned into.

    `allowed_*` and `limit_*` decide which streams are re-encoded, `target_*` what into. Bitrates are in kbps (audio
    per channel), languages ISO 639-2 codes, codecs and containers ffprobe names.
    """

    allowed_containers: list[str] = field(default_factory=lambda: ["mp4"])
    allowed_video_codecs: list[str] = field(default_factory=lambda: ["h264"])
    allowed_audio_codecs: list[str] = field(default_factory=lambda: ["aac"])

    target_extension: str = ".mp4"
    target_container: str = "mp4"

    target_video_codec: str = "h264"
    target_video_bitrate: int = 2250

    target_audio_codec: str = "aac"
    target_audio_channel_bitrate: int = 64
    target_audio_languages: list[str] = field(default_factory=lambda: ["original", "eng", "cze"])
    target_audio_channels: int = 2

    # All text subtitles of these languages are extracted next to the output file, see `Job.subtitle_path()`
    target_subtitle_languages: list[str] = field(default_factory=list)

    # Assumed for streams tagged `und` or not tagged at all, before the selection; empty keeps `und`
    undefined_audio_language: str = ""
    undefined_subtitle_language: str = ""

    limit_video_bitrate: int = 2800
    limit_video_height: int = 1080
    limit_audio_channel_bitrate: int = 96

    # Encodes the video even within every limit, e.g. so `Job.start` cuts it frame-accurately; audio keeps its rules
    force_video_encode: bool = False

    # Turned off for filesystems that report a free space that is not there to use
    check_free_space: bool = True

    @property
    def limit_video_width(self) -> int:
        """The width of a 16:9 box, so a wide film is not scaled past it by its height alone."""
        return self.limit_video_height * 16 // 9 // 2 * 2
