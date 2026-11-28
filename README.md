# stem-to-master

Mix and master a song from its aligned stems, with signal processing only.

## Install

Requirements: a Mac with Apple Silicon, and an internet connection for the first run.

```sh
./setup.sh
```

It installs:

- [mise](https://mise.jdx.dev) into `~/.local/bin`, if it isn't installed yet
- Python and uv, at the versions in `mise.toml`, into mise's folder (`~/.local/share/mise`)
- the Python packages in `uv.lock`, into `.venv/`
- the plugins in `plugins.lock`, into `plugins/`, each checked against its SHA-256

Running it again only installs what is missing.

Then run commands through mise, which puts that Python and uv on the path:

```sh
mise exec -- uv run tools/run.py songs/<song>
```

If setup installed mise, it is `~/.local/bin/mise` until `~/.local/bin` is on your `PATH`.

## Benchmark changes

Run `uv run pytest`. Keep before and after copies of the benchmark song folders, including their recipes, renders and checks, and render the after songs one at a time with an empty cache for each (`S2M_CACHE` can point to a fresh folder). `tools/run.py` records the elapsed seconds and whether the cache started empty in `renders/run.json`.

```sh
mise exec -- uv run tools/gate.py <before-songs-dir> <after-songs-dir>
```

Song 030 is the main benchmark, with no official release. The gate checks all five songs with notes in the repo's `songs/` folder. Each after render must be cold, under 100 s and pass every export check. The sum of absolute dB outside the reference min/max ranges in the master's loud-part octaves must not increase by more than 0.01 dB (repeated cold renders matched at this precision). Partial octaves, octaves with no complete reference range, and octaves below -40 dB of relative power in both masters are reported but not scored. Kick low/click, snare body/crack and 500 Hz-8 kHz side/mid must each retain their before level within 1.5 dB. Missing required measurements fail. The official grade is reported where an official exists, and otherwise reported as "no official". It is never used to decide a gate pass.
