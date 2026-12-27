import pytest

from baycone.settings import EncodingSettings
from baycone.subtitles import SubtitleStream, ensure_utf8, language_suffix, select_subtitle_streams, subtitle_flags


def stream(index: int, lang: str, codec: str = "subrip", **kwargs) -> SubtitleStream:
    return SubtitleStream(index=index, lang=lang, codec=codec, **kwargs)


def select(streams: list[SubtitleStream], languages: list[str]) -> list[int]:
    location_config = EncodingSettings(target_subtitle_languages=languages)
    return [s.index for s in select_subtitle_streams(streams, location_config)]


class TestSelect:
    def test_disabled_by_default(self):
        assert select([stream(0, "eng")], []) == []

    def test_follows_the_configured_order(self):
        assert select([stream(0, "eng"), stream(1, "ces")], ["ces", "eng"]) == [1, 0]

    def test_every_stream_of_a_language_in_the_source_order(self):
        assert select([stream(0, "eng"), stream(1, "ces"), stream(2, "eng")], ["eng", "ces"]) == [0, 2, 1]

    def test_repeated_language_selects_its_streams_once(self):
        assert select([stream(0, "ces")], ["ces", "cze"]) == [0]

    def test_bibliographic_codes_are_normalized(self):
        assert select([stream(0, "ces")], ["cze"]) == [0]

    def test_missing_language_is_skipped(self):
        assert select([stream(0, "eng")], ["deu", "eng"]) == [0]

    @pytest.mark.parametrize("codec", ["hdmv_pgs_subtitle", "dvd_subtitle", "dvb_subtitle"])
    def test_bitmap_subtitles_are_skipped(self, codec):
        assert select([stream(0, "eng", codec)], ["eng"]) == []

    def test_a_text_stream_is_selected_next_to_a_bitmap_one(self):
        assert select([stream(0, "eng", "hdmv_pgs_subtitle"), stream(1, "eng", "ass")], ["eng"]) == [1]

    def test_flagged_streams_are_selected(self):
        assert select([stream(0, "eng", flags=("commentary",)), stream(1, "eng")], ["eng"]) == [0, 1]


class TestFlags:
    def test_regular_subtitles_have_none(self):
        assert subtitle_flags({}) == ()
        assert subtitle_flags({"default": 1, "original": 1, "forced": 0}) == ()

    @pytest.mark.parametrize(
        "disposition, flag",
        [
            ("forced", "forced"),
            ("hearing_impaired", "sdh"),
            ("captions", "cc"),
            ("comment", "commentary"),
            ("descriptions", "descriptions"),
            ("visual_impaired", "descriptions"),
            ("karaoke", "karaoke"),
            ("lyrics", "lyrics"),
        ],
    )
    def test_named_by_the_disposition(self, disposition, flag):
        assert subtitle_flags({disposition: 1}) == (flag,)

    def test_several_dispositions_are_combined_without_repeating(self):
        assert subtitle_flags({"hearing_impaired": 1, "forced": 1}) == ("forced", "sdh")
        assert subtitle_flags({"descriptions": 1, "visual_impaired": 1}) == ("descriptions",)


class TestLanguageSuffix:
    def test_uses_two_letters(self):
        assert language_suffix("ces") == "cs"
        assert language_suffix("eng") == "en"

    def test_keeps_three_letters_without_a_short_form(self):
        assert language_suffix("und") == "und"
        assert language_suffix("xyz") == "xyz"


class TestEnsureUtf8:
    TEXT = "1\n00:00:01,000 --> 00:00:02,000\nPříliš žluťoučký kůň úpěl ďábelské ódy\n"

    def test_utf8_is_left_untouched(self, tmp_path):
        path = tmp_path / "a.srt"
        path.write_bytes(self.TEXT.encode("utf-8"))
        ensure_utf8(path)
        assert path.read_bytes() == self.TEXT.encode("utf-8")

    def test_legacy_codepage_is_converted(self, tmp_path):
        path = tmp_path / "a.srt"
        path.write_bytes(self.TEXT.encode("cp1250"))
        ensure_utf8(path)
        assert path.read_text(encoding="utf-8") == self.TEXT

    def test_bom_is_dropped(self, tmp_path):
        path = tmp_path / "a.srt"
        path.write_bytes(self.TEXT.encode("utf-8-sig"))
        ensure_utf8(path)
        assert path.read_bytes() == self.TEXT.encode("utf-8")
