<p align="center">
  <img src="assets/vlogcut-icon.png" width="132" height="132" alt="两个朋友隔着胶片挥手">
</p>

<h1 align="center">vlogcut</h1>

<p align="center"><strong>把手机里的照片和视频，剪成一条你愿意分享的 vlog。</strong></p>

<p align="center">
  <a href="README.md">English</a> · <strong>简体中文</strong>
</p>

<p align="center">
  <a href="https://github.com/zyp5511/vlogcut/releases/download/v1.1.0/after.mp4">
    <img src="assets/vlogcut-demo.gif" width="608" alt="11.5 秒插画样片，最后两位朋友一起入画">
  </a>
</p>

<p align="center">
  <a href="GETTING_STARTED.md#简体中文"><strong>用自己的素材试试</strong></a> · <a href="https://github.com/zyp5511/vlogcut/releases/download/v1.1.0/after.mp4">下载有声样片</a> · <a href="SKILL.md">Skill 说明</a>
</p>

---

**[v1.1.0](CHANGELOG.md)** · 配乐跟着画面走，结尾回应开场。[升级一次，之后剪片时收到新版提醒](GETTING_STARTED.md#更新)。

### 核心能力

- **可选审美体系 + 自主探索新品味** — 内置 4 套气质鲜明的风格（`editorial` 克制电影感、`airy` 日系松弛感、`film` 复古胶片感、`kinetic` 高节奏氛围感），支持用真实素材一键生成 2×2 风格试色板（`scripts/preview_styles.py`），并可自主调研参考合成自定义品味；配套画廊/虚化衬底、纯 FFmpeg 影调统一、跨镜头曝光色温拉平（`scripts/match_exposure.py`）与现代字幕排版。
- **开箱即用的手机剪辑语言（纯 CPU）** — iPhone HEIC / HDR / Dolby Vision 一键转 SDR 工作副本（`scripts/prepare.py`）、60fps 慢动作与延时变速（`speed`）、平滑关键帧摇镜（`framing.to`）、手持防抖（`stabilize`）、双格/三格胶片拼图（`collage`）、极简章节卡（`card`）与跨镜头连续 `.srt` 对白字幕（`subtitles`）。
- **纪录片感「外部背景资料卡」** — 内置免 API Key 的 Wikimedia Commons 搜图与版权溯源脚本（`scripts/fetch_context.py`），可将地图、老照片、文化参考图以 `polaroid` / `card` / `clean` 浮层资料卡自然叠在实拍镜头上，不伪造实拍且保留来源署名。
- **配乐跟着画面走** — 把不同的乐段放回同一个场景试听。有人开口，音乐轻下来。等话说完，旋律再接着走。需要在平台里自己加音乐，也可以拿到一版只留现场声的成片。
- **留住最后的回应** — 有人举手打招呼，给对面的人几秒钟挥回来。把两个人都剪进故事里，再让最后一个音落下。
- **剪完还能接着改** — 导出 MP4、封面和剪辑表，也可以用 FCPXML 继续剪辑。
