// 打开山东大学（威海）智慧教室入口，并把浏览器交给用户手动登录。
// 用法：先创建 run-open.mjs 写入参数，再用 ego-browser 运行该 runner：
//   import { pathToFileURL } from "node:url";
//   globalThis.__SDU_CONFIG__ = { spaceName: "sdu-course-s01-20261226-1530" };
//   await import(pathToFileURL("C:/.../scripts/open-classroom.mjs").href);
//
// 注意：ego-browser nodejs 的脚本不继承 shell 环境变量，参数必须写进 runner 的 __SDU_CONFIG__。

const CFG = globalThis.__SDU_CONFIG__ || {};
const NAME = CFG.spaceName || process.env.SDU_SPACE_NAME || "sdu-smart-classroom";
const ENTRY =
  CFG.entryUrl ||
  process.env.SDU_CLASSROOM_URL ||
  "http://msg.wh.sdu.edu.cn:9005/zhjs-zdb-menuv2.html";

function redact(url) {
  return String(url || "").replace(
    /([?&](?:jwt_token|token|auth_key)=)[^&#]+/gi,
    "$1***",
  );
}

const spaces = await listTaskSpaces();
const existing = spaces.find((s) => s.name === NAME);
if (existing) {
  console.log(
    "SPACE_EXISTS " +
      JSON.stringify({
        id: existing.id,
        name: existing.name,
        ownership: existing.ownership,
      }),
  );
  console.log("请换一个带时间戳的 spaceName，或直接对已有空间运行 snapshot-classroom.mjs。");
  process.exit(2);
}

const task = await createTaskSpace(NAME);
const page = task.page("p1");

try {
  await page.goto(ENTRY);
  await page.waitForTimeout(2500);
  console.log("URL:", redact(await page.url()));
  console.log("TITLE:", await page.title());
  const snap = await page.snapshot({ scope: "full_page" });
  console.log("SNAPSHOT_HEAD:\n" + String(snap).slice(0, 1200));
} catch (err) {
  console.log("GOTO_WARN:", String(err));
  console.log("浏览器窗口仍会保留，用户可在其中手动进入智慧教室。");
}

await task.handOff();
console.log("HANDOFF_OK", NAME);
console.log("下一步：把登录教程发给用户（哪个 ego lite 窗口、在哪里登录、成功回复「已登录」）；若课程名/地点未知一并询问，地点仅支持图西/电子楼（松信楼）/图东/文学楼。用户回复「已登录」后再运行 snapshot-classroom.mjs。");
