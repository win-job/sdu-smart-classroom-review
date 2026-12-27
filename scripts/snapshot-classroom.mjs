// 查看已登录智慧教室页面的可见文字、链接、按钮和完整快照（用于点击「自点播」、找课程、读课次列表）。
// 用法：先创建 run-snapshot.mjs 写入参数，再用 ego-browser 运行该 runner：
//   import { pathToFileURL } from "node:url";
//   globalThis.__SDU_CONFIG__ = {
//     spaceName: "sdu-env-design-20261227-1030",
//     snapshotOut: "C:/.../snapshot-01.json",
//   };
//   await import(pathToFileURL("C:/.../scripts/snapshot-classroom.mjs").href);
//
// 注意：ego-browser nodejs 的脚本不继承 shell 环境变量，参数必须写进 runner 的 __SDU_CONFIG__。

const fs = await import("node:fs");
const path = await import("node:path");

const CFG = globalThis.__SDU_CONFIG__ || {};
const NAME = CFG.spaceName || process.env.SDU_SPACE_NAME || "sdu-smart-classroom";
const OUT = CFG.snapshotOut || process.env.SDU_SNAPSHOT_OUT || path.resolve("classroom-snapshot.json");

function redact(url) {
  return String(url || "")
    .replace(/([?&](?:jwt_token|token|auth_key)=)[^&#\s]+/gi, "$1***")
    .replace(/([?&](?:code|ticket)=)[^&#\s]+/gi, "$1***")
    .replace(/\b(auth_key|jwt_token)=([^&#\s"'<>]+)/gi, "$1=***");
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
    throw new Error(`找不到任务空间 "${name}"。先用 listTaskSpaces() 确认空间名或数字 id。`);
  }
  const sameName = spaces.filter((s) => s.name && s.name === entry.name);
  const key = entry.name && sameName.length === 1 ? entry.name : entry.id;
  if (entry.ownership === "user") return await claimTaskSpace(key);
  if (entry.ownership === "agentDelegatedToUser") return await takeOverTaskSpace(key);
  return await useTaskSpace(key);
}

const task = await resolveSpace(NAME);
const tabs = await task.tabs();
const pages = await task.pages();
if (pages.length === 0) throw new Error("当前任务空间没有可读取的页面。");

const activeLabel = (tabs.find((t) => t.active) || {}).label || pages[0].label;
const ordered = [
  ...pages.filter((p) => p.label === activeLabel),
  ...pages.filter((p) => p.label !== activeLabel),
];

let picked = null;
let info = null;
let snapshot = "";
let lastError = null;
for (const p of ordered) {
  try {
    const data = await p.evaluate(() => {
      const norm = (s) => String(s || "").replace(/\s+/g, " ").trim();
      const links = [...document.querySelectorAll("a[href], [role='link']")]
        .map((a) => ({
          text: norm(a.innerText || a.textContent).slice(0, 120),
          href: a.href || a.getAttribute("href") || "",
        }))
        .filter((x) => x.text || x.href)
        .slice(0, 200);
      const buttons = [...document.querySelectorAll("button, [role='button'], input[type='button'], input[type='submit']")]
        .map((b) => norm(b.innerText || b.value || b.getAttribute("aria-label") || ""))
        .filter(Boolean)
        .slice(0, 120);
      const iframes = [...document.querySelectorAll("iframe")].map((f) => f.src).filter(Boolean);
      return {
        href: location.href,
        title: document.title,
        text: norm(document.body ? document.body.innerText : "").slice(0, 30000),
        links,
        buttons,
        iframes,
      };
    });
    const snap = await p.snapshot({ scope: "full_page" });
    picked = p;
    info = data;
    snapshot = String(snap).slice(0, 60000);
    break;
  } catch (err) {
    lastError = shortError(err);
  }
}

if (!info || !picked) {
  throw new Error("所有页面都无法读取：" + lastError);
}

const output = {
  space: NAME,
  generatedAt: new Date().toISOString(),
  tabs: tabs.map((t) => ({
    label: t.label,
    title: t.title,
    active: !!t.active,
    openedBy: t.openedBy,
    url: redact(t.url),
  })),
  active: {
    label: picked.label,
    title: info.title,
    url: redact(info.href),
    text: info.text,
    links: info.links.map((l) => ({ text: l.text, href: redact(l.href) })),
    buttons: info.buttons,
    iframes: info.iframes.map(redact),
  },
  snapshot: redact(snapshot),
};

fs.mkdirSync(path.dirname(OUT), { recursive: true });
fs.writeFileSync(OUT, JSON.stringify(output, null, 2), "utf8");

console.log(
  JSON.stringify(
    {
      ok: true,
      snapshot_file: OUT,
      space: NAME,
      active: {
        label: picked.label,
        title: info.title,
        url: redact(info.href),
        text_length: info.text.length,
        link_count: info.links.length,
        button_count: info.buttons.length,
        iframe_count: info.iframes.length,
      },
      preview_text: info.text.slice(0, 900),
      buttons_preview: info.buttons.slice(0, 20),
      links_preview: info.links.slice(0, 15).map((l) => ({ text: l.text, href: redact(l.href) })),
    },
    null,
    2,
  ),
);
