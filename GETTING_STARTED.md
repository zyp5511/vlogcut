# Get started with vlogcut

[English](#english) · [简体中文](#简体中文)

## English

### Install

Paste this into your agent.

```text
Install the vlogcut skill from https://github.com/zyp5511/vlogcut in this project.
```

### Make a vlog

Open your editing project in the agent and give it your footage folder.

> Use personal-vlog to make a vlog from the videos and photos in `./source`. Give me an MP4 to share and the cut plan so I can keep editing.

<details>
<summary>Terminal setup</summary>

Vlogcut uses the [Agent Skills format](https://agentskills.io/specification). Run this from your editing project and choose your agent when prompted.

```sh
npx skills add zyp5511/vlogcut
```

The [skills installer](https://github.com/vercel-labs/skills#install-a-skill) requires Node.js 22.20 or later. For manual installation, [download the release archive](https://github.com/zyp5511/vlogcut/archive/refs/tags/v1.0.0.zip), unpack it as a folder named `personal-vlog`, and import that folder into your agent.

Rendering runs locally with Python 3, FFmpeg with `libx264`, and FFprobe. Put FFmpeg and FFprobe on PATH or set `FFMPEG` and `FFPROBE`. Use Pillow for captions or the sample. For optional motion graphics, see the [HyperFrames guide](references/hyperframes.md).

</details>

<details>
<summary>Reproduce the sample</summary>

Run from the vlogcut repository root.

```sh
demo_dir="$(mktemp -d)"
python3 -m venv "$demo_dir/venv"
. "$demo_dir/venv/bin/activate"
python3 -m pip install Pillow

python3 examples/wave_demo.py "$demo_dir/wave"
python3 scripts/render.py "$demo_dir/wave/before.cut.json" "$demo_dir/wave/before.mp4"
python3 scripts/render.py "$demo_dir/wave/after.cut.json" "$demo_dir/wave/after.mp4"
python3 scripts/check_cut.py "$demo_dir/wave/after.cut.json" "$demo_dir/wave/after.mp4" --out "$demo_dir/wave/review"
```

[Earlier cut MP4](https://github.com/zyp5511/vlogcut/releases/download/v1.0.0/before.mp4) · [Finished sample MP4](https://github.com/zyp5511/vlogcut/releases/download/v1.0.0/after.mp4)

</details>

[Skill instructions](SKILL.md) · [Editing guide](references/editing-aesthetics.md) · [MIT license](LICENSE)

## 简体中文

### 安装

把这句话发给你的 agent。

```text
帮我把 https://github.com/zyp5511/vlogcut 的 skill 装到这个项目里。
```

### 剪一条 vlog

在 agent 里打开剪辑项目，把素材目录交给它。

> 用 personal-vlog 把 `./source` 里的照片和视频剪成一条 vlog。给我一份能发给朋友的 MP4，再给我一份可以继续改的剪辑表。

<details>
<summary>终端安装</summary>

vlogcut 使用通用的 [Agent Skills 格式](https://agentskills.io/specification)。在剪辑项目目录运行下面的命令。安装器提示时，选你平时用的 agent。

```sh
npx skills add zyp5511/vlogcut
```

[安装器](https://github.com/vercel-labs/skills#install-a-skill)需要 Node.js 22.20 或更新版本。手动安装时，[下载发布版源码](https://github.com/zyp5511/vlogcut/archive/refs/tags/v1.0.0.zip)，解压后将完整目录命名为 `personal-vlog`，再导入你的 agent。

本地渲染需要 Python 3、带 `libx264` 的 FFmpeg 和 FFprobe。把 FFmpeg 和 FFprobe 加入 PATH，或设置 `FFMPEG` 和 `FFPROBE`。字幕和样片需要 Pillow。动效按需安装，见[本地精修说明](references/hyperframes.md)。

</details>

<details>
<summary>复现样片</summary>

在 vlogcut 仓库根目录运行。

```sh
demo_dir="$(mktemp -d)"
python3 -m venv "$demo_dir/venv"
. "$demo_dir/venv/bin/activate"
python3 -m pip install Pillow

python3 examples/wave_demo.py "$demo_dir/wave"
python3 scripts/render.py "$demo_dir/wave/before.cut.json" "$demo_dir/wave/before.mp4"
python3 scripts/render.py "$demo_dir/wave/after.cut.json" "$demo_dir/wave/after.mp4"
python3 scripts/check_cut.py "$demo_dir/wave/after.cut.json" "$demo_dir/wave/after.mp4" --out "$demo_dir/wave/review"
```

[原剪法 MP4](https://github.com/zyp5511/vlogcut/releases/download/v1.0.0/before.mp4) · [有声成片 MP4](https://github.com/zyp5511/vlogcut/releases/download/v1.0.0/after.mp4)

</details>

[英文 skill](SKILL.md) · [剪辑指南](references/editing-aesthetics.md) · [MIT 许可证](LICENSE)
