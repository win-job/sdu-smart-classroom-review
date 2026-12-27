// 接管用户已登录的 ego-browser 任务空间，扫描标签页里的视频源并写入 probe.json。
// 用法：先创建 run-probe.mjs 写入参数，再用 ego-browser 运行该 runner：
//   import { pathToFileURL } from "node:url";
//   globalThis.__SDU_CONFIG__ = {
//     spaceName: "sdu-env-design-s01-20261226-1530",
//     probeOut: "C:/.../session-01/probe.json",
//     activeOnly: true,
//   };
//   await import(pathToFileURL("C:/.../scripts/probe-classroom.mjs").href);
//
// 注意：ego-browser nodejs 的脚本不继承 shell 环境变量，参数必须写进 runner 的 __SDU_CONFIG__。
// probe.json 里的候选 URL 含临时 auth_key，只在当前任务内使用，不要发给用户或写进交付物。

const fs = await import("node:fs");
const path = await import("node:path");

const CFG = globalThis.__SDU_CONFIG__ || {};
const NAME = CFG.spaceName || process.env.SDU_SPACE_NAME || "sdu-smart-classroom";
const OUT = CFG.probeOut || process.env.SDU_PROBE_OUT || path.resolve("probe.json");

function redact(url) {
  return String(url || "")
    .replace(/([?&](?:jwt_token|token|auth_key)=)[^&#]+/gi, "$1***")
    .replace(/([?&](?:code|ticket)=)[^&#]+/gi, "$1***");
}

function shortError(err) {
  return String(err && err.message ? err.message : err);
}

async function resolveSpace(name) {
  const spaces = await listTaskSpaces();
  const entry =
    spaces.find((s) => s.name === name) ||
    spaces.find((s) => String(s.id) === String(name));
  if (!entry) {
    throw new Error(
      `找不到任务空间 "${name}"。先用 listTaskSpaces() 确认空间名或数字 id。`,
    );
  }
  const sameName = spaces.filter((s) => s.name && s.name === entry.name);
  const key = entry.name && sameName.length === 1 ? entry.name : entry.id;
  if (entry.ownership === "user") return await claimTaskSpace(key);
  if (entry.ownership === "agentDelegatedToUser") return await takeOverTaskSpace(key);
  return await useTaskSpace(key);
}

const task = await resolveSpace(NAME);
const tabs = await task.tabs();
const activeByLabel = new Map(tabs.map((t) => [t.label, !!t.active]));
const activeLabel = (tabs.find((t) => t.active) || {}).label || null;
const activeOnly = Boolean(CFG.activeOnly) || process.env.SDU_PROBE_ACTIVE_ONLY === "1";
const allPages = await task.pages();
const activePages = activeOnly && activeLabel
  ? allPages.filter((p) => p.label === activeLabel)
  : allPages;
const pages = activePages.length > 0 ? activePages : allPages;
if (activeOnly && pages === allPages && activeLabel) {
  console.log("WARN: 没找到当前活动标签页，改为扫描全部标签页。");
}

const parsedPages = [];
for (const p of pages) {
  let data;
  try {
    data = await p.evaluate(() => {
      const clean = (u) => String(u || "").split("#")[0];
      const videos = [...document.querySelectorAll("video")].map((v) => {
        let audioTracks = null;
        try {
          audioTracks = v.audioTracks ? v.audioTracks.length : null;
        } catch (_) {}
        return {
          src: clean(v.currentSrc || v.src || ""),
          duration: Number.isFinite(v.duration) ? v.duration : null,
          muted: !!v.muted,
          paused: !!v.paused,
          readyState: v.readyState,
          videoWidth: v.videoWidth,
          videoHeight: v.videoHeight,
          audioTracks,
        };
      });
      const resources = performance
        .getEntriesByType("resource")
        .map((e) => e.name)
        .filter((n) => /\.(mp4|m3u8|m4a|mp3|aac|flv)(\?|$)/i.test(n));
      const iframes = [...document.querySelectorAll("iframe")]
        .map((f) => f.src)
        .filter(Boolean);
      return {
        href: location.href,
        title: document.title,
        text: (document.body ? document.body.innerText : "").slice(0, 3000),
        videos,
        resources,
        iframes,
      };
    });
  } catch (err) {
    data = { error: shortError(err), href: "", title: "", text: "", videos: [], resources: [], iframes: [] };
  }
  parsedPages.push({ label: p.label, ...data });
}

const candidateMap = new Map();
function addCandidate(url, meta) {
  if (!url || !/^https?:\/\//i.test(url)) return;
  const cleanUrl = String(url).split("#")[0];
  let entry = candidateMap.get(cleanUrl);
  if (!entry) {
    entry = { url: cleanUrl, score: 0, sources: [], pages: [], duration: null, muted: null };
    candidateMap.set(cleanUrl, entry);
  }
  if (meta.score > entry.score) entry.score = meta.score;
  if (!entry.sources.includes(meta.source)) entry.sources.push(meta.source);
  if (!entry.pages.includes(meta.pageLabel)) entry.pages.push(meta.pageLabel);
  if (entry.duration == null && meta.duration != null) entry.duration = meta.duration;
  if (entry.muted == null && meta.muted != null) entry.muted = meta.muted;
}

for (const page of parsedPages) {
  const activeBonus = activeByLabel.get(page.label) ? 5 : 0;
  for (const v of page.videos || []) {
    let score = 10 + activeBonus;
    if (v.muted === false) score += 100;
    if (typeof v.audioTracks === "number" && v.audioTracks > 0) score += 30;
    if (v.duration != null && v.duration >= 60 && v.duration <= 6 * 3600) score += 20;
    if (/\.mp4(\?|$)/i.test(v.src)) score += 10;
    addCandidate(v.src, {
      score,
      source: "video",
      pageLabel: page.label,
      duration: v.duration,
      muted: v.muted,
    });
  }
  for (const r of page.resources || []) {
    const score = 5 + activeBonus + (/\.mp4(\?|$)/i.test(r) ? 5 : 0);
    addCandidate(r, { score, source: "resource", pageLabel: page.label });
  }
}

const candidates = [...candidateMap.values()].sort((a, b) => b.score - a.score);
const top = candidates[0] || null;
const topPage = top
  ? parsedPages.find((p) => top.pages.includes(p.label)) || parsedPages[0]
  : parsedPages.find((p) => activeByLabel.get(p.label)) || parsedPages[0] || null;

const output = {
  space: NAME,
  generatedAt: new Date().toISOString(),
  active_only: activeOnly,
  scanned_pages: pages.map((p) => p.label),
  tabs: tabs.map((t) => ({
    label: t.label,
    title: t.title,
    active: !!t.active,
    openedBy: t.openedBy,
    url: redact(t.url),
  })),
  page: topPage
    ? {
        label: topPage.label,
        title: topPage.title,
        url: redact(topPage.href),
        text_excerpt: String(topPage.text || "").slice(0, 3000),
        iframes: (topPage.iframes || []).map(redact),
        videos: (topPage.videos || []).map((v) => ({
          duration: v.duration,
          muted: v.muted,
          readyState: v.readyState,
          width: v.videoWidth,
          height: v.videoHeight,
        })),
      }
    : null,
  pages: parsedPages.map((p) => ({
    label: p.label,
    title: p.title,
    url: redact(p.href),
    error: p.error || null,
    video_count: (p.videos || []).length,
    text_excerpt: String(p.text || "").slice(0, 1200),
    iframes: (p.iframes || []).map(redact),
  })),
  candidates,
};

fs.mkdirSync(path.dirname(OUT), { recursive: true });
fs.writeFileSync(OUT, JSON.stringify(output, null, 2), "utf8");

const topSummary = top
  ? {
      index: 0,
      host: new URL(top.url).host,
      pathname: new URL(top.url).pathname,
      duration: top.duration,
      muted: top.muted,
      score: top.score,
      sources: top.sources,
      pages: top.pages,
    }
  : null;

console.log(
  JSON.stringify(
    {
      ok: candidates.length > 0,
      probe_file: OUT,
      space: NAME,
      active_only: activeOnly,
      scanned_pages: pages.map((p) => p.label),
      active_tab: activeLabel,
      page: output.page
        ? {
            label: output.page.label,
            title: output.page.title,
            url: output.page.url,
            video_count: output.page.videos.length,
            iframe_count: output.page.iframes.length,
          }
        : null,
      candidate_count: candidates.length,
      top_candidate: topSummary,
    },
    null,
    2,
  ),
);
if (candidates.length === 0) {
  console.log("NO_VIDEO_FOUND：请检查页面快照/iframe，让用户确认视频已打开并点击播放后重试。");
}
