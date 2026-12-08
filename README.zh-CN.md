<p align="center">
  <img src="assets/vlogcut-icon.png" width="132" height="132" alt="两个朋友隔着胶片挥手">
</p>

<h1 align="center">vlogcut</h1>

<p align="center"><strong>把手机里的照片和视频，剪成一条你愿意分享的 vlog。</strong></p>

<p align="center">
  <a href="README.md">English</a> · <strong>简体中文</strong>
</p>

<p align="center">
  <a href="https://github.com/zyp5511/vlogcut/releases/download/v1.0.0/after.mp4">
    <img src="assets/vlogcut-demo.gif" width="608" alt="11.5 秒插画样片，最后两位朋友一起入画">
  </a>
</p>

<p align="center">
  <a href="GETTING_STARTED.md#简体中文"><strong>用自己的素材试试</strong></a> · <a href="https://github.com/zyp5511/vlogcut/releases/download/v1.0.0/after.mp4">下载有声样片</a> · <a href="SKILL.md">Skill 说明</a>
</p>

---

### 核心能力

- **可选审美体系 + 自主探索新品味** — 内置 4 套气质鲜明的风格（`editorial` 克制电影感、`airy` 日系松弛感、`film` 复古胶片感、`kinetic` 高节奏氛围感），支持用真实素材一键生成 2×2 风格试色板（`scripts/preview_styles.py`），并可自主调研参考合成自定义品味；配套画廊/虚化衬底、纯 FFmpeg 影调统一、跨镜头曝光色温拉平（`scripts/match_exposure.py`）与现代字幕排版。
- **开箱即用的手机剪辑语言（纯 CPU）** — iPhone HEIC / HDR / Dolby Vision 一键转 SDR 工作副本（`scripts/prepare.py`）、60fps 慢动作与延时变速（`speed`）、平滑关键帧摇镜（`framing.to`）、手持防抖（`stabilize`）、双格/三格胶片拼图（`collage`）、极简章节卡（`card`）与跨镜头连续 `.srt` 对白字幕（`subtitles`）。
- **纪录片感「外部背景资料卡」** — 内置免 API Key 的 Wikimedia Commons 搜图与版权溯源脚本（`scripts/fetch_context.py`），可将地图、老照片、文化参考图以 `polaroid` / `card` / `clean` 浮层资料卡自然叠在实拍镜头上，不伪造实拍且保留来源署名。
- **零 Key 找歌、结构分析与纯 CPU 人声避让混音** — 无需 API Key 直接按中英文气质搜开放授权配乐与环境音（`scripts/find_music.py`）；纯 CPU 分析 BPM、重拍、高潮片段倒推卡点（`--hook-at`）与真实尾奏拼接（`scripts/analyze_music.py`）；内置多频段人声口袋动态避让、声明式 J/L-cut（`audio_in` / `audio_out`）、轻降噪与房间底噪延续，并支持 `--no-music` 导出抖音/小红书/Reels 无 BGM 精修母版。
- **分享最后一公里与专业工程互操作** — 自动审片与响度/削波/竖屏平台 UI 安全区校验（`scripts/check_cut.py --safe-zone`）、一键生成小红书/抖音/YouTube 封面图（`scripts/make_cover.py`），以及导出标准 FCPXML 1.10 工程（`scripts/export_fcpxml.py`）无缝衔接 Final Cut Pro、DaVinci Resolve 与剪映。
