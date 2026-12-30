# 多课次下载、转写、课件与收尾

## 1. 多课次：先看磁盘，再决定并行度

每节课视频按约 1.1 GB 保守估算（实测 52 分钟 1080p 约 800 MB），另留 2 GB 余量给系统、音频和文档。先查磁盘：

```powershell
Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='C:'" |
  Select-Object @{n='FreeGB';e={[math]::Round($_.FreeSpace/1GB,1)}}
```

- 先看用户工作区/项目所在盘（通常是 C: 或 D:），用**实际保存临时文件的盘**计算。
- 建议并发：`max(1, min(3, floor((FreeGB - 2) / 1.2)))`。不够并行就串行；即使能并行，也不要超过 3 个同时下载，避免占满网络或磁盘。
- 每节独立目录，例如 `...\sdu-course\<slug>\session-01\`，各自放 `probe.json`、`course\audio_ready.json`、`course\lecture_audio.m4a`，避免同名文件冲突。
- 音频提取成功后 `download-and-extract-audio.ps1` 会立即删 `lecture.mp4`；所以并发时实际同时占盘的主要是“正在下载的视频”，音频很小。
- 没有系统 ffmpeg 时**只安装一次**便携版到公共目录，再通过 `-FfmpegPath` 给并行任务共用，避免多个任务同时 pip 安装：

```powershell
$pylib = "$work\_tools\pylib"
& $python -m pip install --disable-pip-version-check --target $pylib imageio-ffmpeg -q
$ff = (Get-ChildItem -Path $pylib -Recurse -Filter 'ffmpeg*.exe' | Select-Object -First 1).FullName
```

**逐节操作节奏：**

1. 在 ego 窗口回到课程列表，点一个选中的课次进入视频页，点播放几秒；
2. 为这节写 `$sessionDir\run-probe.mjs`，设置 `globalThis.__SDU_CONFIG__ = { spaceName, probeOut, activeOnly: true }` 后运行 `probe-classroom.mjs`（每个 session 使用自己的 runner 路径），核对 `page.title/text_excerpt`；
3. 立刻运行下载脚本（多节时用后台任务并行，不超过上面算出的并发数）：

```powershell
& "<SKILL_DIR>\scripts\download-and-extract-audio.ps1" `
  -ProbeJson "$sessionDir\probe.json" -OutDir "$sessionDir\course" -FfmpegPath $ff
```

4. 下载脚本在后台启动后即可回课程列表处理下一节，不必等上一节下载完；总并发不超过算出的上限，分别轮询各节输出。不要把多个正在播放的视频标签同时留着。
5. 下载失败先看是 404/403（直链过期→重新 probe）还是候选无音轨（换候选或让用户提供有声版本）。

如果用户直接提供了本地音频/视频：

- 音频直接进入第 2 节转写；
- 视频用 ffmpeg 提取音频：`ffmpeg -y -i input.mp4 -vn -ac 1 -ar 16000 -c:a aac -b:a 64k session.m4a`，无需 `probe.json`。

## 2. 上传音频并生成智能纪要

1. 确认 `lecture_audio.m4a` 存在且大小正常（查看 `audio_ready.json` 或 `Get-Item`）。
2. 用 `FileBatchUpload({ path_list: ["<绝对路径>"] })` 上传，得到音频 URL。
3. 调用 `analyze_audio` 前先用 `tool_search` 查最新 schema。常见调用：
   ```json
   { "toolName": "analyze_audio", "params": { "audio_uri": "<上传返回的 URL>" } }
   ```
4. 结果通常包含飞书智能纪要 `docUrl` 和 `note_id`。**这份智能纪要文档本身必须交付给用户**，不能只在内部使用；多节要分别记录每节的 `docUrl/note_id` 对应关系。
5. 音频过大上传失败时再压缩（49 分钟 m4a 通常可直接处理）：
   ```powershell
   ffmpeg -hide_banner -loglevel error -y -i lecture.mp4 -vn -ac 1 -ar 16000 -c:a aac -b:a 48k lecture_audio_small.m4a
   ```

## 3. 导出逐字稿并整理 Markdown

先重读当前环境的 `lark-doc`、`lark-meeting`、`lark-drive` Skill，按现行语法执行；常见路径：

```powershell
# 1) 找到 note_id
lark-cli docs +fetch --doc "<docUrl>" --doc-format markdown --as user > "$sessionDir\doc_fetch.json"

# 2) 查纪要关联产物
lark-cli note +detail --note-id <note_id>

# 3) 若 note_display_type=unified，在项目目录执行；会生成 notes\<note_id>\unified_transcript.md
lark-cli note +transcript --note-id <note_id>

# 4) 重命名飞书文档
lark-cli drive +update-title --url "<docUrl>" --title "《<课程>》<日期>_<课次>｜智能纪要与逐字稿" --as user
```

- 不是 `unified` 纪要时，不要硬用 `note +transcript`；按 `note +detail` 返回的 `verbatim_doc_token` 用 `lark-cli docs +fetch --doc <token> --doc-format markdown` 读取。
- 逐字稿整理成 Markdown（每节一份）：

```powershell
& $python "<SKILL_DIR>\scripts\format-transcript.py" `
  --input "<原始逐字稿.md>" `
  --output "<项目目录>\《<课程>》_<日期>_<课次>_课堂逐字稿.md" `
  --course "<课程名>" --session "<课次/节次>" --teacher "<教师>" `
  --class-time "<日期 时间>" --duration "<视频时长>"
```

脚本把 `@说话人 1  01:21` 规整为 `**[01:21] 说话人 1**`，加课程信息头和 ASR 误写提示；不写入任何 token。若没勾选第 2 项，保留这份 md 作为写作依据即可，不必交付。

## 4. 课件抽取与页码标注

```powershell
& $python "<SKILL_DIR>\scripts\extract_courseware.py" "<课件目录>" --out "$work\courseware"
```

- 输出 `manifest.json`、每份课件的 `<序号>_<文件名>.txt`，每页有 `--- 第 N 张/页 ---`。
- 支持 `.pptx`（标准库解析文字、表格、组合形状、备注/SmartArt）和 `.pdf`（PyMuPDF，缺失时 pypdf）。`.ppt` 需先用 PowerPoint COM / LibreOffice 转 `.pptx`/`.pdf`。
- **纯文字只用于定位和记关键词**；公式、装置图、表格必须看页面图像：用 PowerPoint 导出 PDF 后用 `Read` 查看对应页，或用 PyMuPDF 渲染关键页再 `Read`。不要凭残缺文字编公式。
- 给知识点标页码格式：`【课件：《<文件名>》第 N 页】`。一页里找不到明确依据就写「页码待核对」，不猜。多个课件重复同一知识点时，引用讲得最完整或老师强调的那一页。
- 没课件时开头写「未结合课件」。

## 5. 生成 Word / Markdown / HTML 交付物

1. 生成 `.docx` 前先读当前环境的 `word/SKILL.md`，按它的流程创建/转换；中文文件名保持与 `SKILL.md` 第八步一致。
2. 只生成用户勾选的范围：
   - **1 每节复习重点 Word**：`《<课程>》<日期>_<课次>_复习重点.docx`，每节一个文件，不混入其他课次；
   - **2 课堂逐字稿 Markdown**：`《<课程>》_<日期>_<课次>_课堂逐字稿.md`；
   - **3 A/B 模拟卷 Word**：`《<课程>》<范围>_模拟卷A.docx` 和 `..._模拟卷B.docx`，每份卷末附参考答案与解析；
   - **4 考前突击重点 Word**：`《<课程>》考前突击重点.docx`，合并**所有选中课次**做综合重点；
   - **5 章节/分段背诵版 HTML**：按章 `<课程名>_第X章_背诵版.html` 或按课次组 `<课程名>_<起始课次>-<结束课次>_背诵版.html`；复制 `assets/recitation-template.html` 填写，严格按 `references/recitation-html.md` 复核老师原话与重点归属。
3. 有本地课件时：选项 1、4、5 的知识点后标注课件页码；考前突击里可加一列「课件位置」。
4. Word 文档检查标题层级、表格边框、序号、加粗是否正常；中文不要乱码，公式符号清楚（不用乱码上下标）。
5. 选项 5 必须运行校验（逐字稿保留到校验通过后再清理）：
   ```powershell
   python "<SKILL_DIR>\scripts\verify_recitation_html.py" "<背诵版.html>" --transcript "<逐字稿1.md>" --transcript "<逐字稿2.md>"
   ```
   校验 0 error 后再人工抽查“重点句之后是否跨过过渡语误收下一内容”；HTML 单文件离线打开，老师原话不参与遮罩。

## 6. 交付前清理清单

只删本任务创建的临时物，不动用户原文件：

- `lecture.mp4`、`lecture_audio*.m4a`
- `pylib/`、公共 `_tools/` 便携 ffmpeg
- 每个 session 的 `probe.json`、`audio_ready.json`、`doc_fetch.json`
- `courseware/` 临时抽取目录、渲染图片、`snapshot-*.json`
- `notes/<note_id>/` 导出副本（逐字稿已整理进 `.md` 后）
- 任何含 `auth_key`/`jwt_token` 的中间文件

保留：项目目录里的最终 Word/Markdown/HTML 交付物、飞书智能纪要链接。交付前用 `Grep` 检查最终文档是否含 `auth_key|jwt_token|cookie`，应为 0 处。选项 5 的逐字稿要等 `verify_recitation_html.py` 校验通过后再按清理清单处理。

## 7. 故障兜底

| 现象 | 处理 |
|---|---|
| `probe.json` 无候选 | 确认活动标签是该课次视频页并已点击播放；重跑 `probe`；看 `snapshot-classroom.mjs` 的 iframe，仍不行请用户手动打开视频或提供音视频 |
| 下载 403 / 直链过期 | 回视频页重新点播放并重新 `probe`，成功后立刻下载；不要复用旧链接 |
| 视频有画面但无可用音频 | 脚本自动换下一条候选（通常有一条未静音流）；全部失败就请用户提供有声版本或手动录音 |
| 下载中途断掉 | 删半成品重跑下载脚本；支持断点续传时可用 `curl.exe -C -`，但确认服务端返回 206 |
| 磁盘不足 | 降到串行，每节提取音频后立刻删视频；清理旧的临时视频/渲染图；必要时先处理部分课次再继续 |
| 并行 pip 安装冲突 | 预装一次便携 ffmpeg 到公共目录，并行任务全部用 `-FfmpegPath` 指向同一个 exe |
| `analyze_audio` 超时/报错 | 检查上传 URL 和文件大小；压缩后重试；工具不可用时让用户在豆包客户端上传音频，把纪要/逐字稿贴回 |
| 转写专业词明显不对 | 对照课件/教材修正；没把握保留原词并标「ASR 疑似误写，待核对」 |
| 找不到某节课或登录过期 | `task.handOff()` 把窗口交还用户，请其重新登录/打开课程页或指出入口，再 `snapshot` 继续 |
| 用户取消/关闭浏览器 | 不硬开新空间；停止执行，说明已完成到哪一步，不交付半成品 |
| 项目目录已有同名交付物 | 非本任务旧文件不要覆盖；先问用户或加 `_v2`/日期后缀另存 |
