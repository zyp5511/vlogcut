# Get started with vlogcut

[English](#english) · [简体中文](#简体中文)

## English

### Install

Paste this into your agent.

```text
Install the vlogcut skill from https://github.com/zyp5511/vlogcut in this project.
```

### Updates

**On v1.0.0?** Ask your agent to update personal-vlog once. From v1.1.0, a lead agent following this skill checks the [latest stable release](https://github.com/zyp5511/vlogcut/releases/latest) during interactive editing, at most once every 24 hours. Each new version gets a single notice per shared cache. Editing continues without a response. For email or GitHub notifications between edits, select **Watch → Custom → Releases** on the repository.

Use the same project and installation scope as before. For Skills CLI installs, run `npx skills update personal-vlog`. If the install is untracked, use `npx skills add zyp5511/vlogcut` in the original project. For a clean, dedicated Git clone on main, use `git pull --ff-only`. For manual copies, re-import the [release](https://github.com/zyp5511/vlogcut/releases/latest) as `personal-vlog`. Preserve any local changes. Check `VERSION` in the active folder and reload the skill.

The checker makes a public GitHub API request. It sends no files, project paths or credentials. It caches release information in `vlogcut/updates.json` under XDG_CACHE_HOME, LOCALAPPDATA or ~/.cache. No background process runs. Set `VLOGCUT_NO_UPDATE_CHECK=1` to disable network checks. From the skill folder run `python3 scripts/check_update.py --offline` for the installed version or `--force` for a manual refresh. [Release history](CHANGELOG.md)

### Make a vlog

Open your editing project in the agent and give it your footage folder.

> Use personal-vlog to make a vlog from the videos and photos in `./source`. Show me a style lookbook before polishing, score and mix it cleanly, and give me an MP4 to share plus the cut plan so I can keep editing.

<details>
<summary>Terminal setup</summary>

Vlogcut uses the [Agent Skills format](https://agentskills.io/specification). Run this from your editing project and choose your agent when prompted.

```sh
npx skills add zyp5511/vlogcut
```

The [skills installer](https://github.com/vercel-labs/skills#install-a-skill) requires Node.js 22.20 or later. For manual installation, clone or download this repository as a folder named `personal-vlog` and import that folder into your agent.

Everything runs locally on CPU with Python 3, FFmpeg (with `libx264`), and FFprobe—no GPU or external API keys required. Put FFmpeg and FFprobe on `PATH` or set `FFMPEG` and `FFPROBE`. Install Pillow (`pip install Pillow`) for captions, chapter cards, context inserts, style lookbooks, cover images, and the sample. For optional animated motion titles, see the [HyperFrames guide](references/hyperframes.md).

</details>

<details>
<summary>Built-in local toolkit</summary>

- `scripts/prepare.py` — Convert iPhone HEIC photos and tone-map HDR/Dolby Vision videos into SDR working copies with a provenance `manifest.json`.
- `scripts/review.py` & `scripts/review_faces.swift` — Build adaptive contact sheets with `fps`, orientation, capture time/GPS, exposure stats, and macOS Vision face-crop framing suggestions.
- `scripts/preview_styles.py` — Render a 2×2 lookbook comparing `editorial`, `airy`, `film`, `kinetic`, and custom taste specs on your own footage.
- `scripts/match_exposure.py` — Gently harmonize shot-to-shot brightness, contrast, and color temperature toward a hero reference clip.
- `scripts/fetch_context.py` — Search and download openly licensed maps, archival photos, and landmark images from Wikimedia Commons with automatic attribution metadata.
- `scripts/find_music.py` — Search and download openly licensed music and ambient beds by vibe (`airy`, `editorial`, `film`, `kinetic`, `ambience`) via Openverse with automatic `.license.json` attribution.
- `scripts/analyze_music.py` — Pure-CPU music & speech analyzer: LUFS, BPM, downbeats, energy sections, chorus hook back-timing (`--hook-at`), natural `tail_splice` plans, and per-shot dialogue loudness checks.
- `scripts/render.py` — Render reproducible `cut.json` plans (styles, mattes, film grades, `speed`, `framing.to` pans, `stabilize`, `collage`, `card`, `insert`, `.srt` `subtitles`, declarative `audio_in`/`audio_out` J/L-cuts, `location_denoise`, `room_tone_tail`, multiband vocal-pocket ducking, and `--no-music` platform masters).
- `scripts/audition_music.py` — Audition an excerpt against the rough cut and align musical events with specific frames.
- `scripts/review_sound.py` — [Review a mix](references/audio-review.md) with timed evidence when audio input is unavailable.
- `scripts/check_cut.py` — Inspect cut frames by PTS, EBU R128 loudness/clipping warnings, near-silence, optional dialogue residual, and `--safe-zone douyin|xiaohongshu|reels` UI guides.
- `scripts/make_cover.py` — Generate framed social cover thumbnails (`xhs`, `douyin`, `reels`, `youtube`, `square`) inheriting your cut's style and grade.
- `scripts/export_fcpxml.py` — Export `cut.json` (including speed ramps, transitions, collages, context inserts, subtitle markers, audio roles, and J/L-cuts) to FCPXML 1.10.

</details>

<details>
<summary>Reproduce the sample & run tests</summary>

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
python3 scripts/preview_styles.py "$demo_dir/wave/together.png" --out "$demo_dir/wave/lookbook.png"

# Run the automated regression test suite
python3 -m unittest discover -s tests -v
```

[Earlier cut MP4](https://github.com/zyp5511/vlogcut/releases/download/v1.1.0/before.mp4) · [Finished sample MP4](https://github.com/zyp5511/vlogcut/releases/download/v1.1.0/after.mp4)

</details>

[Skill instructions](SKILL.md) · [Style presets](references/style-presets.md) · [Music & mixing](references/music-and-sound.md) · [Context inserts](references/context-inserts.md) · [Editing guide](references/editing-aesthetics.md) · [MIT license](LICENSE)

## 简体中文

### 安装

把这句话发给你的 agent。

```text
帮我把 https://github.com/zyp5511/vlogcut 的 skill 装到这个项目里。
```

### 更新

**还在用 v1.0.0？** 请 Agent 先帮你更新一次 personal-vlog。从 v1.1.0 开始，主 Agent 按本 Skill 剪片时，每 24 小时最多检查一次[最新正式版](https://github.com/zyp5511/vlogcut/releases/latest)。共享同一份缓存的 Agent 对同一新版只提醒一次。你可以继续剪片，有需要再说“更新”。想在不剪片时也收到通知，可在 GitHub 仓库选择 **Watch → Custom → Releases**。

在原项目里按原来的安装方式和范围更新。Skills CLI 用户运行 `npx skills update personal-vlog`。如果安装记录缺失，重新运行 `npx skills add zyp5511/vlogcut`。独立克隆且 main 工作区干净时可运行 `git pull --ff-only`。手动安装请重新下载[发布包](https://github.com/zyp5511/vlogcut/releases/latest)，将文件夹命名为 `personal-vlog` 后重新导入。保留本地改动，检查实际加载目录中的 `VERSION`，再重新载入 Skill。

检查时只请求 GitHub 公开接口，不上传素材、项目路径或凭据。版本信息缓存在 XDG_CACHE_HOME、LOCALAPPDATA 或 ~/.cache 下的 `vlogcut/updates.json`，没有后台进程。设置 `VLOGCUT_NO_UPDATE_CHECK=1` 可关闭联网检查。在 Skill 目录运行 `python3 scripts/check_update.py --offline` 查看本地版本，或用 `--force` 主动刷新。[查看更新记录](CHANGELOG.md)

### 剪一条 vlog

在 agent 里打开剪辑项目，把素材目录交给它。

> 用 personal-vlog 把 `./source` 里的照片和视频剪成一条 vlog。精修前先用我的素材出风格试色板让我挑风格，配乐和混音处理干净，给我一份能分享的 MP4 和可以继续改的剪辑表。

<details>
<summary>终端安装</summary>

vlogcut 使用通用的 [Agent Skills 格式](https://agentskills.io/specification)。在剪辑项目目录运行下面的命令。安装器提示时，选你平时用的 agent。

```sh
npx skills add zyp5511/vlogcut
```

[安装器](https://github.com/vercel-labs/skills#install-a-skill)需要 Node.js 22.20 或更新版本。手动安装时，克隆或下载本仓库并将完整目录命名为 `personal-vlog`，再导入你的 agent。

所有核心能力都在本地纯 CPU 运行，只需 Python 3、带 `libx264` 的 FFmpeg 和 FFprobe，**不需要 GPU，也不需要任何外部 API Key**。把 FFmpeg 和 FFprobe 加入 `PATH`，或设置 `FFMPEG` 和 `FFPROBE`。字幕、章节卡、背景资料卡、风格试色板、封面图和样片需要 Pillow（`pip install Pillow`）。动效花字按需安装，见[本地精修说明](references/hyperframes.md)。

</details>

<details>
<summary>内置本地工具一览</summary>

- `scripts/prepare.py` — 批量将 iPhone HEIC 照片转 SDR JPEG、将 HDR/Dolby Vision 视频 tone-map 为 SDR 工作副本，并保留 `manifest.json` 原片溯源。
- `scripts/review.py` & `scripts/review_faces.swift` — 按时长自适应抽帧生成接触表，输出 `fps`、横竖屏、拍摄时间/GPS、曝光统计，以及 macOS Vision 人脸安全裁切坐标。
- `scripts/preview_styles.py` — 用你自己的实拍帧一键生成 2×2 风格试色板，对比 `editorial`、`airy`、`film`、`kinetic` 及自定义品味。
- `scripts/match_exposure.py` — 以基准镜头为准，温和自动拉平相邻手机镜头的亮度、反差与色温跳变。
- `scripts/fetch_context.py` — 免 API Key 通过 Wikimedia Commons 检索并下载开放许可地图、历史老照与地标高清图，自动保存来源与协议元数据。
- `scripts/find_music.py` — 免 API Key 通过 Openverse 按中英文气质（`治愈`/`旅行`/`胶片`/`卡点`/`环境音`）搜寻下载开放授权配乐与环境音，自动保存 `.license.json`。
- `scripts/analyze_music.py` — 纯 CPU 音乐与对白分析：LUFS、BPM、重拍、段落能量、高潮倒推卡点（`--hook-at`）、真实尾奏拼接（`tail_splice`）及逐镜头音量平衡建议。
- `scripts/render.py` — 渲染可复现的 `cut.json`（风格预设、画廊/虚化衬底、胶片调色、变速 `speed`、关键帧摇镜 `framing.to`、手持防抖 `stabilize`、双/三拼图 `collage`、章节卡 `card`、浮层资料卡 `insert`、跨镜头 `.srt` 字幕、声明式 J/L-cut `audio_in`/`audio_out`、轻降噪与房间底噪延续、多频段人声口袋避让，以及抖音/小红书 `--no-music` 无 BGM 母版）。
- `scripts/audition_music.py` — 在粗剪画面中试听音乐，将乐句对准具体动作。
- `scripts/review_sound.py` — 听不到音频时，按时间码[核对画面、转写和音轨](references/audio-review.md)。
- `scripts/check_cut.py` — 按 PTS 抽帧核验切点、检测响度/削波告警与异常静音，并支持 `--safe-zone douyin|xiaohongshu|reels` 竖屏平台 UI 安全区参考线。
- `scripts/make_cover.py` — 一键生成继承成片风格与调色的小红书/抖音/Reels/YouTube 封面图。
- `scripts/export_fcpxml.py` — 将 `cut.json` 导出为标准 FCPXML 1.10 工程，可直接导入 Final Cut Pro、DaVinci Resolve 或剪映继续精调。

</details>

<details>
<summary>复现样片与运行测试</summary>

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
python3 scripts/preview_styles.py "$demo_dir/wave/together.png" --out "$demo_dir/wave/lookbook.png"

# 运行全套自动化回归测试
python3 -m unittest discover -s tests -v
```

[原剪法 MP4](https://github.com/zyp5511/vlogcut/releases/download/v1.1.0/before.mp4) · [有声成片 MP4](https://github.com/zyp5511/vlogcut/releases/download/v1.1.0/after.mp4)

</details>

[英文 skill](SKILL.md) · [风格预设](references/style-presets.md) · [配乐与混音](references/music-and-sound.md) · [背景资料卡](references/context-inserts.md) · [剪辑指南](references/editing-aesthetics.md) · [MIT 许可证](LICENSE)
