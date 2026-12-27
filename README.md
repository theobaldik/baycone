# Baycone

[![Tests](https://github.com/theobaldik/baycone/actions/workflows/tests.yml/badge.svg)](https://github.com/theobaldik/baycone/actions/workflows/tests.yml)
[![PyPI](https://img.shields.io/pypi/v/baycone?logo=pypi&logoColor=white)](https://pypi.org/project/baycone/)
[![Release](https://img.shields.io/github/v/release/theobaldik/baycone)](https://github.com/theobaldik/baycone/releases)
[![Docker Pulls](https://img.shields.io/docker/pulls/theobaldik/baycone?logo=docker&logoColor=white)](https://hub.docker.com/r/theobaldik/baycone)
[![Image Size](https://img.shields.io/docker/image-size/theobaldik/baycone/latest?logo=docker&logoColor=white)](https://hub.docker.com/r/theobaldik/baycone)
[![Python](https://img.shields.io/badge/python-3.14-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/github/license/theobaldik/baycone)](LICENSE)

**Media pipeline for self-hosted libraries**

Baycone watches one or more media directories for new video files and automatically transcodes them with
`ffmpeg` into a streaming-friendly MP4 — h264 / AAC with the moov atom up front. Built for Jellyfin, but the output is
plain MP4 that any player handles.

## Features

- Watches multiple directories for new video files (configurable poll interval)
- Transcodes to **h264 or hevc / AAC** MP4 using a two-pass `libx264` / `libx265` encode — h264 in 8-bit (`yuv420p`) for
  broad player support, hevc in 10-bit Main10 (`yuv420p10le`, SDR)
- Scales larger videos down to fit 1920×1080 (configurable, up to 3840×2160), crops black bars at the top and bottom,
  and tone maps HDR10 / HLG to SDR — all only when the video is re-encoded anyway
- Moves the moov atom to the front of the file (`-movflags +faststart`) for instant streaming
- Keeps the original audio language plus your preferred languages, one track per language at the preferred channel
  count, and drops the rest
- Optionally extracts all text subtitles of the languages you choose to UTF-8 `.srt` files next to the output, named
  for Jellyfin by their kind (forced, hearing impaired, commentary, ...)
- Strips all metadata and cover art, and tags every audio track with its language and channel layout
- Skips files that already meet the target codec / container / bitrate requirements, only remuxes files whose
  container alone differs, and copies the video stream when only the audio needs re-encoding
- Encodes the video of one file at a time, while files that only need a remux or their audio encoded are processed
  alongside it instead of waiting for hours. Within a location, files are taken alphabetically by their path
- Waits for files that are still being copied in, and never touches the original until the encoded result has been
  written successfully. A file that fails is left in place and retried once it is modified
- Survives restarts, crashes and power loss: the library only ever gets complete files, an interrupted file is picked
  up again (straight from the second pass when the first one had finished), and failed files stay remembered
- Waits for free disk space instead of failing, and stops an ffmpeg that hangs
- Runs as a Docker container; configured entirely through a YAML file and environment variables
- Ships a standalone CLI (`baycone-cli`) for one-off transcodes, and the same pipeline as a Python library

## Limitations

- Commentary, audio description and other special audio tracks are always dropped. They are recognized by their
  disposition flags only, so an unflagged one can still be picked as a regular track of its language.
- MP4 has no "original" track flag — the original language is marked by being the first (default) track. The flag is
  kept when `target_container` is Matroska.
- Subtitles are never kept in the output; text ones can be extracted to external `.srt` files, bitmap ones (PGS,
  VobSub) are dropped.
- An unreported video bitrate is estimated from the file size and duration, minus the reported audio bitrates. Audio
  whose bitrate is not reported counts as video, so such a file may be re-encoded although it is within the limits,
  and that audio is always re-encoded.
- Two sources that differ only in their extension (`movie.mkv` and `movie.avi`) produce the same `movie.mp4`; the one
  processed later replaces the other's output. Both originals are kept.
- An encode interrupted during its first pass, or part-way through its second, repeats that pass from the start.
- Only one Baycone instance may run on a location at a time.
- An encode and a remux running side by side each check the free space for themselves, so together they can need
  more than either one checked for.
- An aborted copy is recognized by data missing from the end of the duration the header declares. A copy cut off
  within its last 30 seconds, or any cut-off MPEG-TS (its duration is estimated from the data present), is still
  processed.
- HEVC output does not play in every browser: Chrome and Edge need hardware decoding, Firefox mostly lacks it. TVs,
  phones and Safari play it.
- Dolby Vision profile 5 (no HDR10 base layer) is not supported and comes out with wrong colors. Profiles 7 and 8
  carry an HDR10 base layer and are tone mapped from that.

## Directory structure

Each watched root directory gets the following subdirectories created automatically:

```
videos/
├── .baycone/
│   ├── passlogfiles/       ← two-pass log files (temporary, kept for a resume)
│   ├── encoded/            ← intermediate encoded files (temporary)
│   ├── optimized/          ← finished files before they are moved into place (temporary)
│   ├── copy/               ← the same for the remux running alongside an encode (temporary)
│   ├── state.json          ← failed files and the files in progress
│   └── config.override.yml ← optional, see Configuration
├── _baycone_originals/   ← original files are moved here after encoding
└── _baycone_processed/   ← finished MP4s are moved here
```

A finished file appears in `_baycone_processed/` in one step, already complete and synced to disk, and only then is
its original moved to `_baycone_originals/`. An original is never overwritten there: when a file of the same name
is processed again, the newer one is archived as `movie.1.mkv`, `movie.2.mkv`, ...

## Configuration

Copy `config.yml.example` to `config/config.yml` (`mkdir config && cp config.yml.example config/config.yml`) and
edit it. The minimal config is:

```yaml
locations:
  - path: movies         # relative to BAYCONE_LOCATIONS
  - path: tv-shows
```

All fields except the `path` in `locations` are optional and fall back to the built-in values shown below:

```yaml
ffmpeg_path: ffmpeg      # bare names are looked up on PATH
ffprobe_path: ffprobe
poll_interval: 5.0       # seconds between directory scans

defaults:
  allowed_extensions: [ .mp4, .mkv, .avi, .m4v, .mov, .webm ]

  # A file is left as-is when all of these already hold.
  allowed_containers: [ mp4 ]
  allowed_video_codecs: [ h264 ]
  allowed_audio_codecs: [ aac ]
  limit_video_bitrate: 2800         # kbps, h264 equivalent — files below this are not re-encoded
  limit_video_height: 1080          # larger videos are scaled down to fit 1920x1080
  limit_audio_channel_bitrate: 96   # kbps per channel, aac equivalent
  force_video_encode: false         # encode the video even when it is within every limit

  # Used when a file does have to be re-encoded.
  target_extension: .mp4
  target_container: mp4
  target_video_codec: h264          # h264 or hevc
  target_video_bitrate: 2250        # kbps of the target codec — never upscales above the source bitrate
  target_audio_codec: aac
  target_audio_channel_bitrate: 64  # kbps per channel
  target_audio_languages: [ original, eng, cze ]  # kept in this order
  target_audio_channels: 2          # preferred channel count per language
  target_subtitle_languages: [ ]    # e.g. [ eng, cze ]: all their text subtitles are extracted to .srt files
  undefined_audio_language: ""      # e.g. eng: assumed for audio tracks tagged und or untagged
  undefined_subtitle_language: ""   # the same for subtitles
  check_free_space: true            # wait for disk space, see "Failed and waiting files"

locations:
  - path: movies
  - path: tv-shows
    target_video_bitrate: 1800        # location-level overrides are supported
  - path: movies-4k
    allowed_video_codecs: [ h264, hevc ]
    limit_video_height: 2160
    limit_video_bitrate: 16000
    target_video_codec: hevc
    target_video_bitrate: 8000
```

Each location inherits from `defaults` and can override any field individually. See
[`config.yml.example`](config.yml.example) for a fully commented file.

### Audio tracks

The output holds one track for each language in `target_audio_languages` that the file has, in that order, and every
other audio track is dropped. `original` in the list stands for the **original language** — the track flagged
`original`, otherwise the first audio track. Its position decides where the original goes (`[ pol, original ]` puts
Polish first), and leaving it out drops the original. When none of the listed languages is found, the original is kept
anyway, so a file never loses its audio.

A track without a language (`und`, or no tag at all) counts as `undefined_audio_language` when that is set, e.g.
`eng` for a location of English films: it is selected and tagged as that language. Left empty, it stays `und`.

When a language has several tracks, the one with `target_audio_channels` channels wins; without an exact match, the
fewest channels above it, otherwise the most channels below it. Tracks flagged as commentary, audio description,
hearing impaired, karaoke or lyrics are never kept. The first track is the default one, and each track is tagged with
its language and channel layout ("Stereo", "Surround 5.1", ...). Tracks within the limits are copied, the rest are
re-encoded. A video without any audio track is processed into a video-only file.

### Subtitles

Off by default. All **text** subtitles of the languages in `target_subtitle_languages` (ISO 639-2, like audio) are
extracted to external SRT files next to the processed file. The files are named the way
[Jellyfin](https://jellyfin.org/docs/general/server/media/movies#external-subtitles-and-audio-tracks) reads them, with
the kind of subtitles and the two-letter language code:

| Subtitles                              | File                                              |
|----------------------------------------|---------------------------------------------------|
| Regular                                | `mymovie.cs.srt`                                  |
| Forced                                 | `mymovie.forced.cs.srt`                           |
| For the hearing impaired               | `mymovie.sdh.cs.srt`                              |
| Closed captions                        | `mymovie.cc.cs.srt`                               |
| Commentary                             | `mymovie.commentary.cs.srt`                       |
| Descriptions for the visually impaired | `mymovie.descriptions.cs.srt`                     |
| Karaoke, lyrics                        | `mymovie.karaoke.cs.srt`, `mymovie.lyrics.cs.srt` |
| Second of the same language and kind   | `mymovie.2.cs.srt`, `mymovie.forced.2.cs.srt`     |

The kind is recognized by the stream's disposition flags only, so an unflagged stream is named as a regular one, and a
stream with several flags gets all of them (`mymovie.forced.sdh.cs.srt`). Bitmap subtitles (PGS, VobSub) are skipped,
and there is no `original` shortcut. The SRT files are always written as UTF-8, a legacy codepage (e.g. Windows-1250)
is detected and converted. A failed extraction is logged as a warning and never fails the file. A subtitle stream
without a language counts as `undefined_subtitle_language` when that is set, like audio does.

A location can also be reconfigured at runtime without restarting the service by dropping a
`.baycone/config.override.yml` file into it; it is re-read whenever it changes and applies to that location only.
Removing it restores the location's settings from `config.yml`.

`config.yml` itself is re-read whenever it changes; a file already being processed finishes with the settings it
started with. A file that cannot be loaded is logged, and the previous configuration stays in use. In Docker, mount the
directory holding the config, not the file: editors save by replacing the file, which a single-file bind mount does not
see. Environment variables still need a restart.

### Failed and waiting files

A file that fails is left where it is and skipped. This is remembered in `.baycone/state.json`, so it also holds
after a restart. A failed file is tried again when

- the file itself changes (it is copied again or `touch`ed), or
- the configuration is reloaded, which may be the fix: edit or `touch` `config.yml` to retry the failed files of
  every location, or a location's `config.override.yml` to retry just its own.

The same goes for a file the service, or the process handling the file, died on three times in a row (a crash, a
kill or a power loss, not a regular stop) and for an ffmpeg that made no progress for 30 minutes. A regular stop
interrupts every file in progress, and they are picked up again on the next start.

Before a file is processed, the free space of its location is compared with the expected size of the output. While
there is too little, the file is not failed: the location is paused and checked again every 5 minutes, other
locations carry on. Filesystems that do not report their space are not checked. For one that reports a free space
that is not really there to use, as some network shares do, turn the check off with `check_free_space: false` for
that location.

## Environment variables

| Variable            | Default (Docker)     | Description                                |
|---------------------|----------------------|--------------------------------------------|
| `BAYCONE_CONFIG`    | `/config/config.yml` | Path to the YAML config file               |
| `BAYCONE_LOCATIONS` | `/locations`         | Base directory for relative location paths |

There is usually no need to override the variables when running in Docker.

## Running with Docker Compose

```yaml
# compose.yml
services:
  baycone:
    image: theobaldik/baycone:0.10.0
    user: "1000:1000"
    # Comes back after a crash or a reboot; interrupted files are picked up again
    restart: unless-stopped
    logging:
      driver: json-file
      options:
        max-size: "10m"
        max-file: "3"
    # ffmpeg parses untrusted media: no network, no privilege escalation, and
    # nothing writable beyond the mounts and the temp dir
    network_mode: none
    read_only: true
    tmpfs:
      - /tmp
    cap_drop:
      - ALL
    security_opt:
      - "no-new-privileges:true"
    environment:
      BAYCONE_CONFIG: /config/config.yml
      BAYCONE_LOCATIONS: /locations
    volumes:
      - ./config:/config:ro
      - /your/movies:/locations/movies
      - /your/tv-shows:/locations/tv-shows
```

```bash
docker compose up -d
docker compose logs -f baycone   # follow what the service is doing
```

Each file logs what will happen to it, then its progress in 10 % steps with an estimate of the remaining time:

```
Processing 'Show/Season 1/episode.mkv' (0:42:10)
Video: hevc 5200 kbps, encode to h264 2250 kbps
Audio: eng Surround 5.1 (ac3 -> aac 384 kbps), ces Stereo (aac, copy); 2 track(s) dropped
'Show/Season 1/episode.mkv' Encoding 1st pass: 40 %, ETA 0:07:12
```

Published tags use the plain version — `theobaldik/baycone:0.1.0`, `:0.1`, `:latest`.

The container runs as a non-root user, uid/gid **1000** by default, so it needs read and write access to the mounted
directories. Point `user:` at whichever host account owns your media if that isn't uid 1000:

```bash
id -u; id -g        # host ids to use
```

Keep machine-specific paths in a `compose.override.yml` — Compose merges it automatically and it is git-ignored.

## Building the image

```bash
docker compose build
```

The Dockerfile uses a multi-stage build: `uv` installs Baycone and its dependencies in a builder stage, and only the
virtual environment is copied into the final `python:3.14-slim` image alongside `ffmpeg`.

## Running locally (without Docker)

Requires Python 3.14, `ffmpeg`, and `ffprobe` on `PATH`.

```bash
uv sync
BAYCONE_CONFIG=config/config.yml BAYCONE_LOCATIONS=/your/media uv run baycone-service
```

## Standalone CLI

`baycone-cli` runs the service's pipeline on a single file, without a watched location: the same analysis, encode
decisions, audio track selection and crash-safe output. The input file is never moved or modified.

```bash
pip install baycone          # or `uv tool install baycone`, or `bin/baycone` from a checkout

baycone-cli movie.mkv                          # result in _baycone_processed/movie.mp4 next to the input
baycone-cli movie.mkv --output /media/out.mp4
baycone-cli movie.mkv -l cze -l eng -v 1800    # audio languages in order, video bitrate
baycone-cli movie.mkv --remux-only             # never encode, only remux into MP4
baycone-cli trailer.mp4 --start 0:07 --end 2:21.5 --force-video-encode  # frame-accurate cut
baycone-cli movie.mkv --info                   # print the analysis as JSON and exit
```

| Flag                            | Default                | Description                                             |
|---------------------------------|------------------------|---------------------------------------------------------|
| `--output`                      | `_baycone_processed/`  | Output file                                             |
| `--work-dir`                    | `.baycone/cli/`        | Temporary files; the default one is removed afterwards  |
| `-l`, `--language`              | `original` `eng` `cze` | Audio language to keep, repeatable, in order            |
| `-v`, `--video-bitrate`         | `2250`                 | Target video bitrate in kbps                            |
| `-a`, `--audio-bitrate`         | `64`                   | Target audio bitrate per channel in kbps                |
| `--codec`                       | `h264`                 | Target video codec, `h264` or `hevc`                    |
| `--subtitles`                   | none                   | Language to extract all text subtitles of, repeatable   |
| `--undefined-language`          | keep `und`             | Audio language assumed for tracks without one           |
| `--undefined-subtitle-language` | keep `und`             | Subtitle language assumed for streams without one       |
| `--start`, `--end`              | none                   | Cut from / at a position, `[[HH:]MM:]SS[.fff]`          |
| `--force-video-encode`          | off                    | Encode the video even within every limit                |
| `--remux-only`                  | off                    | Copy every stream, only remux into the target container |
| `--info`                        | off                    | Print the analysis as JSON and exit                     |
| `--ffmpeg`, `--ffprobe`         | `ffmpeg`, `ffprobe`    | Binaries to use                                         |

A cut is exact only when the video is encoded: a copied video starts at the keyframe before `--start`, so add
`--force-video-encode` for a source that is already within limits.

Exit codes: `0` success, `1` the file could not be processed, `2` invalid arguments, `130` stopped by Ctrl+C.

## Using as a library

The `baycone` package holds the pipeline without any service state, configuration file or environment variables:

```bash
pip install baycone          # or `uv add baycone`
```

```python
from pathlib import Path

from baycone import BayconeError, Encoder, EncodingSettings, Job

settings = EncodingSettings(target_video_bitrate=1800, target_audio_languages=["original", "eng"])
job = Job(input_file=Path("movie.mkv"), output_file=Path("out/movie.mp4"), work_dir=Path("work"))

try:
    Encoder(settings, on_progress=lambda step, percent: print(step, percent)).process(job)
except BayconeError as e:
    ...  # the input is untouched and no output is left behind
```

`EncodingSettings` takes the same keys as the `defaults` section of `config.yml`. `Encoder.process()` raises
`InsufficientSpaceError` before writing anything when the work directory lacks space, `InvalidFileError` for an
unreadable or truncated file, `EncodingError` when FFmpeg fails and `SourceChangedError` when the input changed while
it was processed. Keep `work_dir` on the same filesystem as `output_file`, otherwise publishing copies the file.
`Job(..., start=7.0, end=141.5)` cuts the video to that range of the source, in seconds, and an out-of-range cut
raises `InvalidCutError` before anything is written. The cut is frame-accurate when the video is encoded; a copied
video starts at the keyframe before `start`, so set `force_video_encode=True` for a source within limits.
`Analyzer(settings).analyze(path)` returns the analysis alone. The library logs through `logging` under `baycone.*`
and configures no handlers.

## Running tests

```bash
uv run pytest
```

## Documentation

Architecture and behavior diagrams live in [`docs/`](docs) as PlantUML sources with rendered SVGs:

| Diagram                                               | Shows                                    |
|-------------------------------------------------------|------------------------------------------|
| [`class_structure`](docs/class_structure.svg)         | Classes and their relations              |
| [`processing_activity`](docs/processing_activity.svg) | End-to-end flow for a single file        |
| [`processing_sequence`](docs/processing_sequence.svg) | Service ↔ watcher ↔ encoder polling loop |
| [`encoding_sequence`](docs/encoding_sequence.svg)     | Analyze → encode → optimize → publish    |

Regenerate them after editing a `.puml` with `plantuml -tsvg -nometadata docs/*.puml`.

## Contributing

Code is formatted with [Black](https://black.readthedocs.io/) — line length **120**, target version **`py314`** — as
configured under `[tool.black]` in [`pyproject.toml`](pyproject.toml). Run it over the project before committing; no
other flags are needed, since the settings come from the config file:

```bash
black .
```

Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/), and
[`CHANGELOG.md`](CHANGELOG.md) follows [Common Changelog](https://common-changelog.org/).

`master` is the trunk branch — small changes, single-commit features and fixes land there directly, while larger changes
go through a `feature/...` branch (prepended with the issue number where one exists) and are merged back once complete.
Releases are tagged `v0.1.0` / `v1.0.0`, and fixes for a release older than the latest `major.minor` go on a
`support/v1.1.x`-style branch instead of `master`. The `v` prefix belongs to git refs only — Docker image tags use the
plain version (`theobaldik/baycone:0.1.0`, `:0.1`, `:latest`).

The repository is a uv workspace: the library and the CLI (repo root) are published to PyPI as `baycone`, the service
(`service/`) is published as the Docker image. Both share one version, one tag and one changelog.

The version lives in [`pyproject.toml`](pyproject.toml) and is bumped everywhere it is repeated (lock file, compose
image tags, docs) with [bump-my-version](https://github.com/callowayproject/bump-my-version):

```bash
uvx bump-my-version bump patch   # or minor / major; add --dry-run -v to preview
```

See [`AGENTS.md`](AGENTS.md) for the full set of project conventions.

## License

Baycone is released under the [MIT License](LICENSE).

### Third-party components

Baycone's Python dependencies are charset-normalizer (MIT), colorlog (MIT) and PyYAML (MIT). They are installed from
PyPI and no third-party code is vendored into this repository.

The published Docker image additionally bundles system packages that keep their own licenses — most notably `ffmpeg`,
which Debian builds with `--enable-gpl` (libx264 / libx265) and distributes under the GPL. Baycone runs `ffmpeg` and
`ffprobe` as external processes and does not link against them, so the MIT license covers Baycone's own source only; the
image as a whole is a collection of separately licensed works.

The bundled packages are unmodified Debian packages. Their license texts are kept inside the image under
`/usr/share/doc/<package>/copyright`, the summary below travels with the image as
[`NOTICE`](NOTICE) at `/usr/share/doc/baycone/NOTICE`, and the source is available from Debian via
[sources.debian.org](https://sources.debian.org) or:

```bash
apt-get source ffmpeg
```
