// 任务结束：归还用户浏览器空间。只关闭 agent 创建的标签页；用户自己打开的页面会保留。
// 用法：先创建 run-finish.mjs 写入参数，再用 ego-browser 运行该 runner：
//   import { pathToFileURL } from "node:url";
//   globalThis.__SDU_CONFIG__ = { spaceName: "sdu-env-design-s01-20261226-1530" };
//   await import(pathToFileURL("C:/.../scripts/finish-classroom.mjs").href);
//
// 注意：ego-browser nodejs 的脚本不继承 shell 环境变量，参数必须写进 runner 的 __SDU_CONFIG__。

const CFG = globalThis.__SDU_CONFIG__ || {};
const NAME = CFG.spaceName || process.env.SDU_SPACE_NAME || "sdu-smart-classroom";

function redact(url) {
  return String(url || "").replace(
    /([?&](?:jwt_token|token|auth_key)=)[^&#]+/gi,
    "$1***",
  );
}

const spaces = await listTaskSpaces();
const entry =
  spaces.find((s) => s.name === NAME) ||
  spaces.find((s) => String(s.id) === String(NAME));

if (!entry) {
  console.log("ALREADY_CLOSED", NAME);
  process.exit(0);
}

const sameName = spaces.filter((s) => s.name && s.name === entry.name);
const key = entry.name && sameName.length === 1 ? entry.name : entry.id;

let task;
if (entry.ownership === "user") {
  task = await claimTaskSpace(key);
} else if (entry.ownership === "agentDelegatedToUser") {
  task = await takeOverTaskSpace(key);
} else {
  task = await useTaskSpace(key);
}

const tabs = await task.tabs();
console.log(
  "BEFORE_FINISH " +
    JSON.stringify(
      tabs.map((t) => ({
        label: t.label,
        title: t.title,
        active: !!t.active,
        openedBy: t.openedBy,
        url: redact(t.url),
      })),
      null,
      2,
    ),
);

await task.finish({ keep: [] });
console.log("FINISH_OK", NAME);
