# 浏览器登录、自点播查课与接管

本文件负责「找可控浏览器 → 必要时经同意安装 ego lite → 打开智慧教室并教用户登录 → 登录后进自点播查课次 → 逐节探测视频」。转写和文档格式见 `processing.md` 与 `review-format.md`。

## 1. 先找可直接控制的浏览器

```powershell
Get-Command ego-browser -ErrorAction SilentlyContinue
ego-browser skill
ego-browser nodejs -e "console.log('ego-browser ready')"
```

- 先读本机 `ego-browser` Skill，再运行 `ego-browser skill` 看当前完整指南；每轮新会话或上下文压缩后都要重跑，API 以它为准。本 Skill 的脚本只使用稳定 API：`listTaskSpaces`、`createTaskSpace`、`useTaskSpace`、`claimTaskSpace`、`takeOverTaskSpace`、`task.page/pages/tabs/handOff/finish`、`page.goto/evaluate/snapshot`。
- **重要：`ego-browser nodejs` 的脚本不继承 shell 环境变量（v2.3.1 实测 `$env:SDU_*` 读不到）。** 不要用 `$env:SDU_SPACE_NAME`、`$env:SDU_PROBE_OUT` 传参；本 Skill 的所有 `scripts/*.mjs` 都从 `globalThis.__SDU_CONFIG__` 读参数。每个任务在工作目录（路径不要带空格，如 `C:\Users\<用户>\DoubaoWork\sdu-course\<课程>\`）里单独写 `run-open.mjs`、`run-snapshot.mjs`、`run-probe-01.mjs`、`run-finish.mjs`，把绝对路径和配置写进 runner：
  ```js
  import { pathToFileURL } from "node:url";
  globalThis.__SDU_CONFIG__ = {
    spaceName: "sdu-env-design-20261227-1030",
    probeOut: "C:/Users/<用户>/DoubaoWork/sdu-course/env-design-20261227/session-01/probe.json",
    activeOnly: true,
  };
  await import(pathToFileURL("C:/.../sdu-smart-classroom-review/scripts/probe-classroom.mjs").href);
  ```
  然后只运行 runner：`ego-browser nodejs -e "await import('file:///C:/.../run-probe-01.mjs')"`。
- 如果当前会话已有别的可直接控制浏览器（例如已连接的浏览器自动化工具，能操作页面并读 DOM），也可用它打开下面的智慧教室地址；此时不使用 ego 脚本，按对应工具的指南操作。若只有截图/桌面点击能力而无法读取页面，尽量用 ego-browser；没有 ego-browser 时按下一节询问安装。
- 找不到 `ego-browser`，或 `ego-browser skill` 报 `Unknown command: skill`：
  1. **先询问用户**：
     > 当前没有检测到可以直接控制的浏览器。要不要我按官方脚本下载安装 ego lite？安装时可能出现 UAC 弹窗，需要你点“是”，并完成首次引导；装好后我打开智慧教室让你登录。
  2. 用户同意后，读 `ego-browser` Skill 的 `references/install.md` 和对应系统安装说明（Windows：`references/install-windows.md`）。Windows 运行官方脚本（路径以本机实际为准）：
     ```powershell
     powershell -NoProfile -ExecutionPolicy Bypass -File "<ego-browser skill目录>\scripts\install.ps1"
     ```
     工具调用给至少 10 分钟超时；提醒用户留意任务栏/屏幕上的 UAC，并完成 ego lite 首次 onboarding（导入数据、命令行注册）。
  3. 用户确认 onboarding 完成后重跑 `Get-Command ego-browser` 和 `ego-browser nodejs -e "console.log('ego-browser ready')"`；若当前终端 PATH 还没刷新，用安装脚本打印的完整路径（`& "<完整路径>" skill`）。
  4. **不要擅自升级已有 ego lite**；只有用户明确同意才运行 `ego-browser upgrade`。
  5. 用户拒绝安装或确实无法控制浏览器：请用户自己下载/导出本机视频或音频（或已有逐字稿），从后面的转写/整理继续；不要影响用户正常使用电脑。

## 2. 打开智慧教室并把登录教程发给用户

命名任务空间：`sdu-<课程简写>-<YYYYMMDD-HHMM>`（小写英文/数字/连字符）。例如：

```powershell
$skill = "C:\Users\你的用户名\DoubaoWork\skills\sdu-smart-classroom-review"
$work  = "C:\Users\你的用户名\DoubaoWork\sdu-course\env-design-20261227"
New-Item -ItemType Directory -Force -Path $work | Out-Null
```

用 Write 新建 `$work\run-open.mjs`：

```js
import { pathToFileURL } from "node:url";
globalThis.__SDU_CONFIG__ = { spaceName: "sdu-env-design-20261227-1030" };
await import(pathToFileURL("C:/Users/你的用户名/DoubaoWork/skills/sdu-smart-classroom-review/scripts/open-classroom.mjs").href);
```

运行：

```powershell
ego-browser nodejs -e "await import('file:///C:/Users/你的用户名/DoubaoWork/sdu-course/env-design-20261227/run-open.mjs')"
```

- 脚本会创建任务空间、打开 `http://msg.wh.sdu.edu.cn:9005/zhjs-zdb-menuv2.html`、打印页面标题/快照，并调用 `task.handOff()`；输出 `HANDOFF_OK` 表示已交给用户。
- 如果 `SPACE_EXISTS`：换一个带时间戳的 `spaceName`；或确认用户就在这个空间里后直接进入下一节（对已有空间运行快照脚本）。
- PowerShell 的 `-e` 只放单引号包住的 `runner.mjs` 的 `import(...)`，路径用正斜杠且尽量不带空格/中文；参数、中文路径都写在 runner 文件里。

**发给用户的登录教程（说清哪个浏览器、在哪里登录，可按语气微调）：**

> 已打开山东大学（威海）智慧教室。请在刚弹出的 **ego lite 浏览器窗口** 里操作（任务栏点 ego lite 图标切过去；不是系统自带浏览器，也不是聊天窗口）：
> 1. 看地址栏，应是 `msg.wh.sdu.edu.cn:9005/zhjs-zdb-menuv2.html`。
> 2. 如果跳到山东大学统一身份认证页，就在这个窗口用学号和密码登录（按提示完成二次验证）；如果先看到智慧教室首页，点页面上的“登录 / 统一身份认证”入口再登录。
> 3. **登录成功后不要关闭窗口，回聊天回复“已登录”**；密码或验证码不要发给我。
>
> 如果还没告诉我，请顺便回复：① 课程名称；② 上课地点（只支持：图西、电子楼（松信楼）、图东、文学楼；其他楼查不到回放）。

发完即结束本轮等待，不轮询、不代替用户登录、不读取 cookies。**课程地点不在支持范围（图西、电子楼/松信楼、图东、文学楼）时直接说明无法整理，不要继续。**

## 3. 用户回复「已登录」：进「自点播」查课次

先读当前页面，再决定点哪里：

用 Write 新建 `$work\run-snapshot.mjs`（`snapshotOut` 换成当前要保存的绝对路径）：

```js
import { pathToFileURL } from "node:url";
globalThis.__SDU_CONFIG__ = {
  spaceName: "sdu-env-design-20261227-1030",
  snapshotOut: "C:/Users/你的用户名/DoubaoWork/sdu-course/env-design-20261227/snapshot-01.json",
};
await import(pathToFileURL("C:/Users/你的用户名/DoubaoWork/skills/sdu-smart-classroom-review/scripts/snapshot-classroom.mjs").href);
```

运行：

```powershell
ego-browser nodejs -e "await import('file:///C:/Users/你的用户名/DoubaoWork/sdu-course/env-design-20261227/run-snapshot.mjs')"
```

`snapshot-classroom.mjs` 会接管/认领同一空间，把活动页面的标题、URL、可见文字（最多 30000 字）、链接、按钮和快照写进 `snapshot-01.json`，控制台只打印脱敏预览。用 `Read` 看 `snapshot-01.json` 的 `active.text`、`active.links` 和 `snapshot`。

按页面实际内容操作：

1. **点击「自点播」**：在快照/文字里找「自点播」入口（实际可能是「课程点播」或同名菜单），点击后等待加载；按需再跑一次 `snapshot-classroom.mjs` 确认进入了点播页。选择器用法以当前 `ego-browser skill` 指南为准（例如先取快照 ref 再 `page.click(ref)`，或 `page.click('text="自点播"')`）。
2. **打开课程**：按用户给的「课程名称 + 地点」在列表中定位并点击。若页面先让选楼宇/教室，就按地点筛选；**不要点进其他楼**。课程名有多个同名时，让用户确认教师或地点。
3. **读取课次日期列表**：看课程详情/课次列表页的可见文字，记录页面实际显示的日期、星期、时间、节次/课次、教师、时长等；有分页、展开、“更多”就展开/翻页再读。页面没显示的不编造。
4. 如果找不到「自点播」、找不到课程、列表为空或登录已过期：执行 `await task.handOff()` 把窗口交还用户，请其在窗口里登录/进入课程页面或发一张截图；不要让用户把账号密码发来。用户再次确认后继续。

**把查到的课次清单发给用户**，并按 `SKILL.md` 第三步询问：要总结哪些课次、总结范围（1 每节复习重点 Word / 2 逐字稿 md / 3 A、B 模拟卷 Word / 4 考前突击重点 Word，可多选）以及是否有本地课件路径。等用户回复后，先制定计划并请用户确认，确认后才下载。

## 4. 逐节打开视频并探测直链（多课次注意）

用户确认计划后，对每个选中的课次：

1. 在同一个 ego 空间里回到课次列表，点该日期/课次进入视频页，**点播放几秒确认有画面**。如果该课次需要用户手动点到视频页，可 `task.handOff()` 请用户打开后再接管。
2. 为当前课次写独立 runner（如 `$work\run-probe-01.mjs`），把 `probeOut` 写进该节独立目录，并设 `activeOnly: true` 只扫描当前活动标签页，避免混到其他课次：
   ```js
   import { pathToFileURL } from "node:url";
   globalThis.__SDU_CONFIG__ = {
     spaceName: "sdu-env-design-20261227-1030",
     probeOut: "C:/Users/你的用户名/DoubaoWork/sdu-course/env-design-20261227/session-01/probe.json",
     activeOnly: true,
   };
   await import(pathToFileURL("C:/Users/你的用户名/DoubaoWork/skills/sdu-smart-classroom-review/scripts/probe-classroom.mjs").href);
   ```
   运行：
   ```powershell
   ego-browser nodejs -e "await import('file:///C:/Users/你的用户名/DoubaoWork/sdu-course/env-design-20261227/run-probe-01.mjs')"
   ```
   - 每节用不同 runner 文件名（`run-probe-01.mjs`、`run-probe-02.mjs`…），不要把上一节的参数复用或覆盖。
   - `probe.json` 里的候选 URL 含临时 `auth_key`，只给下载脚本用；控制台只打印脱敏摘要。
   - 读 `probe.json` 确认 `page.title` / `page.text_excerpt` 与当前课次一致，再启动下载。
3. **立即下载**（详见 `processing.md`）：
   ```powershell
   & "$skill\scripts\download-and-extract-audio.ps1" `
     -ProbeJson "$sessionWork\probe.json" -OutDir "$sessionWork\course"
   ```
   大视频放后台，多节并行时按磁盘容量限制并发（最多 3 个，各自 `OutDir` 独立）。
4. 该节下载任务启动后（不必等下载结束），就返回课次列表处理下一节；并行任务不超过磁盘/并发限制，下载在后台继续。已探测的旧视频页面可以关闭（仅关 agent 自己打开的）；不要同时保留多个正在播放的视频标签干扰探测。
5. 如果 `candidate_count=0`：确认当前活动标签就是这个课次的视频页、已点播放；重跑 `probe-classroom.mjs`。还不行就查看 `snapshot-classroom.mjs` 的 iframe/页面快照，或请用户在窗口里手动点开视频。不要拿别的课次或无关 `.mp4` 顶替。
6. 如果 403/直链过期：回到该课次视频页重新点播放并重新 `probe`，然后马上重试下载。

## 5. 接管用户自己打开的空间（兜底）

用户说「我在另一个 ego 窗口已经登录并打开了」时：

1. 先征得用户确认，只能操作其指认的那个空间。
2. 用临时脚本看空间列表：
   ```js
   // round.mjs
   const spaces = await listTaskSpaces();
   console.log(JSON.stringify(spaces.map((s) => ({ id: s.id, name: s.name, ownership: s.ownership })), null, 2));
   ```
   再 `ego-browser nodejs -e "await import('file:///.../round.mjs')"`。
3. 把 `run-snapshot.mjs` 的 `spaceName` 设为该空间的 `name`（重名/无名时用数字 `id`），然后运行 `snapshot-classroom.mjs` 的 runner。脚本按所有权自动 `claimTaskSpace` / `takeOverTaskSpace`。
4. 接管前确认用户没有还在该窗口里操作；结束后不要关闭用户自己打开的标签页。

## 6. 结束时归还浏览器

所有选中课次的音频都提取并确认成功后：

用 Write 新建 `$work\run-finish.mjs`：

```js
import { pathToFileURL } from "node:url";
globalThis.__SDU_CONFIG__ = { spaceName: "sdu-env-design-20261227-1030" };
await import(pathToFileURL("C:/Users/你的用户名/DoubaoWork/skills/sdu-smart-classroom-review/scripts/finish-classroom.mjs").href);
```

运行：

```powershell
ego-browser nodejs -e "await import('file:///C:/Users/你的用户名/DoubaoWork/sdu-course/env-design-20261227/run-finish.mjs')"
```

`finish-classroom.mjs` 调用 `task.finish({ keep: [] })`：只关闭 agent 创建的页面；空间里若还有用户自己开的页面，会保留并归还用户。不要手动关用户页面，也不要在音频未提取完时提前结束。

## 7. 常见问题速查

| 现象 | 处理 |
|---|---|
| 找不到 `ego-browser` | 先问用户是否同意官方脚本安装 ego lite；用户同意后读 install 指南安装，等 onboarding 完成。终端暂未刷新 PATH 就用脚本输出的完整路径 |
| `SPACE_EXISTS` | 换带时间戳的新空间名，或确认后对已有空间跑 `snapshot-classroom.mjs` |
| 用户说登录了但快照仍是登录页 | 让用户确认是在 ego lite 窗口登录并回到聊天；刷新一次快照，仍不行请用户手动登录后回复 |
| 找不到「自点播」入口 | 读 `snapshot-01.json` 里的文字/链接/按钮找实际文案；仍没有就 `handOff` 请用户指出入口或发截图 |
| 课程地点不在支持范围 | 直接说明只支持图西、电子楼（松信楼）、图东、文学楼，其他楼无法进行 |
| 空间 ownership 不符 | 读当前 `ego-browser skill` 的 ownership 说明；只操作用户明确指认的空间，必要时让用户重新用 `open-classroom.mjs` 建新空间登录 |
| 跨域 iframe 里取不到 `<video>` | 让用户在 ego 窗口把视频页作为主标签打开或点播放；用 `snapshot-classroom.mjs` 查看 iframe；不读 cookie、不抓包 |
| 页面刷新后 `page.label` 变了 | 每次脚本都重新取 `task.pages()/tabs()`，不硬编码旧 label；`run-probe-*.mjs` 里设 `activeOnly: true` 可减少干扰 |
| 脚本读到默认空间名 `sdu-smart-classroom` | `ego-browser nodejs` 不继承 shell 环境变量；确认参数写进 runner 的 `globalThis.__SDU_CONFIG__`，且跑的是 runner 而不是直接 import 脚本 |
