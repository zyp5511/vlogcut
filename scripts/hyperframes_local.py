#!/usr/bin/env python3
"""Use the local HyperFrames renderer and audio tools from personal-vlog."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from finish import number
from render import tool

INSTALL_ROOT = Path.home() / ".cache/personal-vlog/hyperframes"
LOCAL_CLI = INSTALL_ROOT / "node_modules/.bin/hyperframes"
CONFIG_DIR = INSTALL_ROOT / "local-config"
SOUNDS = INSTALL_ROOT / "node_modules/hyperframes/dist/skills/media-use/audio/assets/sfx"
MAC_NODE = Path("/Applications/ChatGPT.app/Contents/Resources/node")


def hyperframes(args, capture=False):
    cli = str(LOCAL_CLI) if LOCAL_CLI.is_file() else shutil.which("hyperframes")
    if not cli:
        raise ValueError("HyperFrames is missing. Install the tested version described in references/hyperframes.md.")
    node = shutil.which("node")
    if node is None and MAC_NODE.is_file():
        node = str(MAC_NODE)
    if node is None:
        raise ValueError("HyperFrames requires Node.js 22.19 or newer.")
    ffmpeg, ffprobe = tool("ffmpeg"), tool("ffprobe")
    bin_dirs = [str(Path(binary).parent) for binary in (ffmpeg, ffprobe, node)]
    env = os.environ.copy()
    for key in ("HEYGEN_API_KEY", "HEYGEN_ACCESS_TOKEN", "HYPERFRAMES_API_KEY"):
        env.pop(key, None)
    env.update({
        "PATH": os.pathsep.join([*bin_dirs, env.get("PATH", os.defpath)]),
        "HYPERFRAMES_CONFIG_DIR": str(CONFIG_DIR),
        "HYPERFRAMES_NO_TELEMETRY": "1",
        "HYPERFRAMES_NO_UPDATE_CHECK": "1",
        "HYPERFRAMES_NO_OPTIONAL_INSTALL": "1",
    })
    return subprocess.run([cli, *args], check=True, env=env, text=True,
                          stdout=subprocess.PIPE if capture else None).stdout


def motion(args):
    project = args.project.resolve(strict=True)
    if not (project / "index.html").is_file():
        raise ValueError(f"The HyperFrames project at {project} has no index.html.")
    output = args.output.absolute()
    fmt = output.suffix.lower().lstrip(".")
    if fmt not in ("mov", "mp4") or output.is_symlink():
        raise ValueError("Use a regular .mov path for transparent motion or .mp4 for a complete shot.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".motion-", dir=output.parent) as scratch:
        staged = Path(scratch) / output.name
        flags = ["--fps", args.fps, "--format", fmt, "--output", str(staged)]
        if fmt == "mp4":
            flags.append("--sdr")
        if args.variables_file:
            flags += ["--variables-file", str(args.variables_file.resolve(strict=True))]
        for name in ("start", "end"):
            value = getattr(args, name)
            if value is not None:
                flags += [f"--{name}", str(number(value, name))]
        hyperframes(["render", str(project), *flags])
        if not staged.is_file() or not staged.stat().st_size:
            raise ValueError("HyperFrames did not export a usable file.")
        os.replace(staged, output)
    print(output)


def beats(args):
    start, at = number(args.start, "start"), number(args.at, "at")
    duration = None if args.duration is None else number(args.duration, "duration")
    if start < 0 or at < 0 or (duration is not None and duration <= 0):
        raise ValueError("Use nonnegative start and at values and a positive duration.")
    source = args.source.resolve(strict=True)
    if not source.is_file():
        raise ValueError("Provide one local audio or video file.")
    data = json.loads(hyperframes(["beats", str(source), "--json"], capture=True))
    if not data.get("ok") or not isinstance(data.get("beatTimes"), list):
        raise ValueError("HyperFrames did not return readable beat data.")
    markers = [{"source_seconds": round(t, 4), "cut_seconds": round(at + t - start, 4)}
               for t in data["beatTimes"] if start <= t and
               (duration is None or t < start + duration)]
    print(json.dumps({"source": str(source), "bpm_estimate": data.get("bpm"), "beats": markers},
                     ensure_ascii=False, indent=2))


def sounds(name):
    manifest = SOUNDS / "manifest.json"
    if not manifest.is_file():
        raise ValueError("The local sound catalog is missing. See the install command in references/hyperframes.md.")
    items = json.loads(manifest.read_text(encoding="utf-8"))
    if name is not None:
        if name not in items:
            raise ValueError(f"No sound effect named {name}. Run sounds to see the catalog.")
        items = {name: items[name]}
    result = {key: {**item, "path": str((SOUNDS / item["file"]).resolve(strict=True))}
              for key, item in items.items()}
    print(json.dumps({"license": "https://pixabay.com/service/license-summary/",
                      "credits": str(SOUNDS / "CREDITS.md"), "sounds": result},
                     ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help="Check local rendering dependencies")
    lint = commands.add_parser("lint", help="Lint a local HTML project")
    lint.add_argument("project", type=Path)
    render = commands.add_parser("render", help="Render a local HTML project")
    render.add_argument("project", type=Path)
    render.add_argument("output", type=Path)
    render.add_argument("--fps", default="30")
    render.add_argument("--variables-file", type=Path)
    render.add_argument("--start", type=float)
    render.add_argument("--end", type=float)
    beat = commands.add_parser("beats", help="Map music beats to timeline seconds")
    beat.add_argument("source", type=Path)
    beat.add_argument("--start", type=float, default=0, help="Source in-point in seconds")
    beat.add_argument("--at", type=float, default=0, help="Timeline in-point in seconds")
    beat.add_argument("--duration", type=float, help="Duration of the music used in the edit")
    audio = commands.add_parser("audio", help="Measure peaks, transients, and loudness as JSON")
    audio.add_argument("source", type=Path)
    sfx = commands.add_parser("sounds", help="List installed sound effects, local paths, and licenses")
    sfx.add_argument("name", nargs="?")
    catalog = commands.add_parser("presets", help="Search public HyperFrames components")
    catalog.add_argument("--tag", default="transition")
    preset = commands.add_parser("add-preset", help="Fetch a public component into a HyperFrames project")
    preset.add_argument("name")
    preset.add_argument("project", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "doctor":
            hyperframes(["doctor"])
        elif args.command == "lint":
            hyperframes(["lint", str(args.project.resolve(strict=True))])
        elif args.command == "render":
            motion(args)
        elif args.command == "beats":
            beats(args)
        elif args.command == "sounds":
            sounds(args.name)
        elif args.command == "presets":
            hyperframes(["catalog", "--tag", args.tag, "--type", "component", "--json"])
        elif args.command == "add-preset":
            if re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", args.name) is None:
                raise ValueError("Choose a component name from the presets output.")
            hyperframes(["add", args.name, "--dir", str(args.project.resolve(strict=True)),
                         "--no-clipboard", "--json"])
        else:
            source = args.source.resolve(strict=True)
            if not source.is_file():
                raise ValueError("Provide one local audio or video file.")
            hyperframes(["audio", str(source), "--quality", "fast", "--only",
                         "moments,onsets,loudness", "--json"])
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"HyperFrames failed. {exc}\n")


if __name__ == "__main__":
    main()
