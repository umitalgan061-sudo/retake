import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const tool = require("../tools/firebase_hosting_storage.cjs");

const version = (id, time, status = "FINALIZED", bytes = 100, email = "user@example.com", files = 10) => ({
  name: `sites/retake06-ua/versions/${id}`, createTime: time, status, versionBytes: String(bytes),
  fileCount: String(files), createUser: { email }
});

const versions = [
  version("c77198aaaaaaaaaa", "2026-12-09T08:02:00Z", "FINALIZED", 122e6, "pc@example.com", 629),
  version("ab74bcaaaaaaaaaa", "2026-12-09T06:00:00Z", "FINALIZED", 122e6, "pc@example.com", 629),
  version("0615f7aaaaaaaaaa", "2026-12-09T02:55:00Z", "FINALIZED", 60e6, "firebase-adminsdk-x@p.iam.gserviceaccount.com", 210),
  version("7d1a6faaaaaaaaaa", "2026-12-08T16:01:00Z", "FINALIZED", 118e6),
  version("ceef18aaaaaaaaaa", "2026-12-08T11:18:00Z", "FINALIZED", 110e6),
  version("deadbeefaaaaaaaa", "2026-11-20T10:00:00Z", "DELETED", 50e6),
  version("feedfaceaaaaaaaa", "2026-11-19T10:00:00Z", "ABANDONED", 0)
];

test("prune keeps the live version, the newest N and explicit keeps; ignores non-finalized", () => {
  const live = versions[0].name;
  const plan = tool.planPrune(versions, live, 2);
  assert.deepEqual(plan.keep.map(tool.versionId).map((id) => id.slice(0, 6)), ["c77198", "ab74bc"]);
  assert.deepEqual(plan.remove.map(tool.versionId).map((id) => id.slice(0, 6)), ["0615f7", "7d1a6f", "ceef18"]);
  assert.equal(plan.bytes, 288e6);
  const withClean = tool.planPrune(versions, live, 1, [tool.matchVersion(versions, "0615f7")]);
  assert.deepEqual(withClean.keep.map((v) => tool.versionId(v).slice(0, 6)), ["c77198", "0615f7"]);
  // An older live version (after a rollback) is never deleted.
  const rolledBack = tool.planPrune(versions, versions[3].name, 1);
  assert.ok(rolledBack.keep.some((v) => v.name === versions[3].name));
  assert.ok(!rolledBack.remove.some((v) => v.name === versions[3].name));
  assert.throws(() => tool.planPrune(versions, live, 0), /--keep/);
});

test("version prefixes must be unambiguous hex", () => {
  assert.equal(tool.versionId(tool.matchVersion(versions, "C77198")), "c77198aaaaaaaaaa");
  assert.throws(() => tool.matchVersion(versions, "zz"), /hex/);
  assert.throws(() => tool.matchVersion(versions, "aaaa"), /matched 0/);
  assert.equal(tool.matchVersion(versions, "live", versions[1].name), versions[1]);
  assert.throws(() => tool.matchVersion(versions, "aaaa"), /first column/);
});

test("arguments, diff and sizes", () => {
  assert.deepEqual(tool.parseArgs(["prune", "--keep", "2", "--also-keep", "0615f7", "--yes"]),
    { command: "prune", positional: [], keep: 2, alsoKeep: ["0615f7"], minus: null, yes: true });
  assert.equal(tool.parseArgs([]).command, "report");
  assert.throws(() => tool.parseArgs(["erase"]), /Unknown command/);
  assert.throws(() => tool.parseArgs(["prune", "--force"]), /Unknown option/);
  assert.deepEqual(tool.diffPaths(["/a", "/b", "/c", "/a"], ["/b"]), ["/a", "/c"]);
  assert.equal(tool.formatBytes(122e6), "116.3 MB");
  assert.equal(tool.formatBytes(10.02 * 1024 ** 3), "10.02 GB");
});

function fakeClient() {
  const calls = [];
  const client = {
    calls,
    async get(url, options = {}) {
      calls.push(["GET", url, options.queryParams]);
      if (url.endsWith("/versions")) return { body: { versions } };
      if (url.endsWith("/channels/live")) return { body: { release: { version: { name: versions[0].name } } } };
      if (url.includes("/c77198aaaaaaaaaa/files")) return { body: { files: [{ path: "/index.html" }, { path: "/private-assets/x.jpg" }] } };
      if (url.includes("/0615f7aaaaaaaaaa/files")) return { body: { files: [{ path: "/index.html" }] } };
      throw new Error("unexpected " + url);
    },
    async delete(url) { calls.push(["DELETE", url]); return { body: {} }; }
  };
  return client;
}

test("dry run never deletes; --yes deletes exactly the planned versions", async () => {
  const client = fakeClient();
  const lines = [];
  await tool.run(["prune", "--keep", "2"], async () => ({ client, email: "me@example.com" }), (line) => lines.push(line));
  assert.equal(client.calls.filter(([method]) => method === "DELETE").length, 0);
  assert.ok(lines.some((line) => line.startsWith("Dry run only")));
  await tool.run(["prune", "--keep", "2", "--also-keep", "0615f7", "--yes"], async () => ({ client, email: "" }), () => {});
  assert.deepEqual(client.calls.filter(([method]) => method === "DELETE").map(([, url]) => url),
    ["/sites/retake06-ua/versions/7d1a6faaaaaaaaaa", "/sites/retake06-ua/versions/ceef18aaaaaaaaaa"]);
});

test("files --minus lists what one release added over another; report marks LIVE and CI/PC", async () => {
  const client = fakeClient();
  const lines = [];
  await tool.run(["files", "live", "--minus", "0615f7"], async () => ({ client, email: "" }), (line) => lines.push(line));
  assert.deepEqual(lines.slice(1), ["/private-assets/x.jpg", "1 path(s)."]);
  const report = [];
  await tool.run([], async () => ({ client, email: "" }), (line) => report.push(line));
  assert.match(report[1], /^c77198 .* PC .* 629 files .* LIVE$/);
  assert.match(report.find((line) => line.startsWith("0615f7")), / CI .* 210 files/);
  assert.match(report.at(-1), /^5 stored versions, /);
});


test("prune refuses unknown live pointer and stops when live changes", async () => {
  assert.throws(()=>tool.planPrune(versions,"",2),/Live finalized version/);
  assert.throws(()=>tool.planPrune(versions,"sites/retake06-ua/versions/unknown",2),/Live finalized version/);
  const client=fakeClient();
  const get=client.get.bind(client);
  let liveReads=0;
  client.get=async (url,opts)=>{
    if(url.endsWith("/channels/live") && ++liveReads>1) return {body:{release:{version:{name:versions[3].name}}}};
    return get(url,opts);
  };
  await assert.rejects(tool.run(["prune","--keep","2","--yes"],async()=>({client}),()=>{}),/Live version changed/);
  assert.equal(client.calls.filter(([method])=>method==="DELETE").length,0);
});
