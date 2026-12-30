# 山威智慧教室复习整理（sdu-smart-classroom-review）

一个面向 **山东大学（威海）智慧教室「自点播」课程回放** 的 AI Agent Skill：引导用户登录智慧教室、查询课次日期，在用户确认课次与交付范围后，并行下载课程回放并提取音轨，生成可直接背诵的复习资料。

> 版本：v2.1.0  
> 适用地点：**图西、电子楼（松信楼）、图东、文学楼**（电子楼又称松信楼，按同一地点处理；其他楼宇不在支持范围）

## 能做什么

- 按「课程名称 + 上课地点」查询课次列表，交由用户确认要整理的课次
- 按用户勾选生成：
  1. `《课程》<日期>_<课次>_复习重点.docx`（每节课一份）
  2. `《课程》_<日期>_<课次>_课堂逐字稿.md`（每节一份，带时间戳）
  3. `《课程》<范围>_模拟卷A.docx`、`《课程》<范围>_模拟卷B.docx`（含答案与解析）
  4. `《课程》考前突击重点.docx`（所有选中课次的综合重点）
  5. `<课程名>_第X章_背诵版.html` 或 `<课程名>_<起始课次>-<结束课次>_背诵版.html`（按章或每几节课一份；只收老师明确提到的重点，每条附老师原话与时间戳，支持关键词遮罩自测）
- 背诵版 HTML 采用「不放哑炮」硬约束：重点标记只属于老师当时讲的那个知识点，重点句后出现“下面 / 接下来 / 另外”等过渡语时，后面刚开始讲的新内容不算本条重点；指代不明或原话找不到就不进必背卡，并可用校验脚本核对每条原话是否逐字出现在逐字稿中
- 支持结合本地 `.pptx` / `.pdf` 课件，在复习重点、考前突击与背诵版 HTML 中标出对应课件页码
- 多课次时先检查磁盘余量，再决定并发数（最多 3 个并行下载任务），音轨提取后立即删除临时视频

## 工作流程

1. **收集信息**：课程名称、上课地点；确认是否能控制浏览器
2. **浏览器准备**：优先寻找可直接控制的浏览器；没有时先征得用户同意，再按 ego-browser 官方脚本安装 ego lite
3. **用户登录**：打开智慧教室入口，让用户在 ego lite 窗口里自行完成统一身份认证（不索要密码/验证码，不读 cookies）
4. **查询课次**：用户回复「已登录」后进入「自点播」，打开课程并读取页面实际显示的课次日期
5. **确认需求**：用户选择课次、交付范围（1–5 项可多选）、章节分组方式以及本地课件路径
6. **计划确认**：列出交付清单、分组、并行策略和预计耗时，用户确认后才执行
7. **处理与生成**：逐节探测视频直链 → 下载并提取 m4a → 上传音频生成智能纪要 → 导出逐字稿 → 生成 Word / Markdown / 背诵版 HTML（HTML 均经原话校验 + 人工复核重点归属）
8. **收尾**：归还浏览器空间，清理临时文件，检查交付物不含 `auth_key` / `jwt_token` / cookie 后分组交付

## 目录结构

```text
sdu-smart-classroom-review/
├── SKILL.md                         # Skill 主流程与硬规则
├── agents/
│   └── openai.yaml                  # 展示名、简介、默认提示词
├── assets/
│   ├── icon.svg                     # 图标
│   └── recitation-template.html     # 章节/分段背诵版 HTML 模板（单文件离线）
├── references/
│   ├── browser-login.md             # 浏览器安装/登录/自点播/逐节探测
│   ├── processing.md                # 并行下载、转写、课件抽取与清理
│   ├── review-format.md             # 五种交付物的写作与排版模板
│   └── recitation-html.md           # 背诵版 HTML 防误判规则、原话核验与制作流程
└── scripts/
    ├── open-classroom.mjs           # 新建 ego 任务空间并打开智慧教室
    ├── snapshot-classroom.mjs       # 读取活动页面文字/链接/按钮/快照
    ├── probe-classroom.mjs          # 扫描当前视频页直链并写 probe.json
    ├── finish-classroom.mjs         # 归还任务空间
    ├── download-and-extract-audio.ps1  # 下载视频并提取 m4a（成功后删视频）
    ├── format-transcript.py         # 整理逐字稿格式
    ├── extract_courseware.py        # 抽取 PPTX / PDF 课件文字与页码
    └── verify_recitation_html.py    # 校验背诵版 HTML 的字段与老师原话逐字匹配
```

## 安装与使用

1. 将整个文件夹放入你的 Agent Skills 目录，例如：
   - Windows：`C:\Users\<用户名>\.agents\skills\sdu-smart-classroom-review`
   - 或当前环境的自定义 skills 目录
2. 确保 `SKILL.md` 在其根目录，且 `scripts/`、`references/` 保持相对位置不变
3. 在对话中提及「山威/山大威海 智慧教室」「课程回放」「自点播」「第几节课」「课堂逐字稿」「复习重点」「考前突击」「模拟卷」「背诵版 HTML」「章节重点」等关键词，或者直接点名 `sdu-smart-classroom-review`
4. 按 Skill 引导提供 **课程名称**、**上课地点**（图西/电子楼（松信楼）/图东/文学楼）并完成登录

## 依赖

- **Windows + PowerShell 7**（下载/音频提取脚本按 Windows 路径编写）
- **Node.js**（运行 `scripts/*.mjs`）
- **ego-browser / ego lite**（并读取其当前 `ego-browser skill` 指南）
- **Python 3**（逐字稿整理、课件抽取）
- 转写与 Word 生成由宿主 Agent 的 `analyze_audio`、`lark-cli`、Word Skill 等能力完成；缺少时按 Skill 中的兜底说明降级处理
- `ffmpeg`：优先使用系统版本，或在公共临时目录安装一次 `imageio-ffmpeg` 便携版并共用
- 课件抽取：`.pptx` 只用标准库；`.pdf` 需要 `PyMuPDF` 或 `pypdf`

## 关于 ego-browser 参数传递（v2.0.1）

`ego-browser nodejs` 的脚本**不继承 shell 环境变量**，因此 `scripts/*.mjs` 统一从 runner 脚本的 `globalThis.__SDU_CONFIG__` 读取参数：

- `spaceName`：任务空间名或数字 id（对应 `open/snapshot/probe/finish`）
- `probeOut`：`probe.json` 输出路径（`probe-classroom.mjs`）
- `activeOnly: true`：只扫描当前活动标签页（`probe-classroom.mjs`）
- `snapshotOut`：快照 JSON 输出路径（`snapshot-classroom.mjs`）
- `entryUrl`：自定义入口 URL（可选，默认智慧教室入口）

具体 runner 写法见 [`references/browser-login.md`](references/browser-login.md)。示例路径中的 `<用户名>` 请替换为本机实际 Windows 用户名。

## 注意与隐私

- 登录只由用户在刚打开的 ego lite 窗口内完成；**不索要密码、验证码，不读取 cookies**
- 视频直链中的 `auth_key` / `jwt_token` 只写入临时 `probe.json`，不写入交付物和最终答复
- 临时视频在成功提取音频后立即删除；任务结束清理 `probe.json`、`snapshot-*.json`、`courseware/` 等中间文件
- 请勿把真实课程录音、视频直链、账号信息或未公开课件提交到公开仓库
- 只依据实际听到/看到的课堂与课件内容整理；不确定的地方标注「待核对」，不编造课次、页码或结论

## 版本记录

- **v2.1.0**：新增选项 5「章节 / 分段背诵版 HTML」：按章或每几节课生成单文件离线背诵页，只收老师明确提到的重点，每条附老师原话与时间戳；加入“重点归属防串台”硬规则（不把重点句后开始的下一内容误当重点）、HTML 模板与 `verify_recitation_html.py` 原话逐字校验
- **v2.0.2**：补充「电子楼 = 松信楼」别名；用户说松信楼时按电子楼识别、询问和筛选课程
- **v2.0.1**：修复 `ego-browser nodejs` 不继承 shell 环境变量的问题，改为 `globalThis.__SDU_CONFIG__` runner 配置；补充占位符路径与多课次 runner 说明
- **v2.0.0**：补齐「找可控浏览器 → 经同意安装 ego lite → 教用户登录 → 自点播查课次 → 确认范围与课件 → 计划确认 → 磁盘感知并行下载 → Word/Markdown 交付」完整流程
- **v1.0.0**：初始版本
