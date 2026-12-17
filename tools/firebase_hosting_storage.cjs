#!/usr/bin/env node
/*
 * Retake Firebase Hosting storage tool (R36). Uses the Firebase CLI's own
 * signed-in account ("firebase login"); no key or token is stored here.
 *
 * Why: the console's "Release storage settings" dialog fails with
 * "Error saving revisions history settings" because the browser blocks its
 * PATCH (CORS: "Method PATCH is not allowed by Access-Control-Allow-Methods").
 * The Hosting REST API itself works from the CLI.
 *
 *   node tools/firebase_hosting_storage.cjs                 # report (read-only)
 *   node tools/firebase_hosting_storage.cjs files live --minus c3bb5f
 *                                                           # paths in one version but not another
 *   node tools/firebase_hosting_storage.cjs prune --keep 2 [--also-keep c3bb5f]
 *                                                           # dry run: what would be deleted
 *   node tools/firebase_hosting_storage.cjs prune --keep 2 --yes
 *                                                           # PERMANENTLY delete those versions
 *
 * Version ids are the first column of `report` (not the console's Hash column).
 * The live version is never deleted. Deleted versions cannot be rolled back.
 */
"use strict";

const { execSync } = require("node:child_process");
const path = require("node:path");

const PROJECT = "projelerim-8fecd";
const SITE = "retake06-ua";

function formatBytes(value) {
  const bytes = Number(value) || 0;
  if (bytes >= 1024 ** 3) return (bytes / 1024 ** 3).toFixed(2) + " GB";
  if (bytes >= 1024 ** 2) return (bytes / 1024 ** 2).toFixed(1) + " MB";
  if (bytes >= 1024) return (bytes / 1024).toFixed(1) + " KB";
  return bytes + " B";
}

function versionId(version) {
  return String(version?.name || "").split("/").pop();
}

/**
 * A version is chosen by the id prefix printed by `report` (the console's
 * "Hash" column is a different value), or "live" for the live version.
 */
function matchVersion(versions, prefix, liveName = "") {
  const wanted = String(prefix || "").trim().toLowerCase();
  if (wanted === "live") {
    const live = versions.find((version) => version.name === liveName);
    if (!live) throw new Error("The live version was not found.");
    return live;
  }
  if (!/^[0-9a-f]{4,}$/.test(wanted)) throw new Error("Version prefix must be at least 4 hex characters: " + prefix);
  const found = versions.filter((version) => versionId(version).toLowerCase().startsWith(wanted));
  if (found.length !== 1) {
    throw new Error(`Version prefix ${wanted} matched ${found.length} versions. `
      + "Use the ids printed by the report (first column), not the console's Hash column.");
  }
  return found[0];
}

function newestFirst(versions) {
  return [...versions].sort((a, b) => String(b.createTime || "").localeCompare(String(a.createTime || "")));
}

/**
 * Finalized versions to delete: everything except the live version, the
 * newest `keep` finalized versions and any explicitly kept version.
 */
function planPrune(versions, liveName, keep, alsoKeep = []) {
  if (!Number.isInteger(keep) || keep < 1) throw new Error("--keep must be a whole number >= 1");
  const finalized = newestFirst(versions.filter((version) => version.status === "FINALIZED"));
  if (!liveName || !finalized.some(v => v.name === liveName)) throw new Error("Live finalized version could not be verified; refusing prune.");
  const protectedNames = new Set([liveName, ...finalized.slice(0, keep).map((version) => version.name),
    ...alsoKeep.map((version) => version.name)].filter(Boolean));
  const remove = finalized.filter((version) => !protectedNames.has(version.name));
  const bytes = remove.reduce((sum, version) => sum + (Number(version.versionBytes) || 0), 0);
  return { keep: finalized.filter((version) => protectedNames.has(version.name)), remove, bytes };
}

function diffPaths(left, right) {
  const other = new Set(right);
  return [...new Set(left)].filter((item) => !other.has(item)).sort();
}

function parseArgs(argv) {
  const args = { command: "report", positional: [], keep: null, alsoKeep: [], minus: null, yes: false };
  const rest = [...argv];
  if (rest[0] && !rest[0].startsWith("--")) args.command = rest.shift();
  while (rest.length) {
    const item = rest.shift();
    if (item === "--keep") args.keep = Number(rest.shift());
    else if (item === "--also-keep") args.alsoKeep.push(rest.shift());
    else if (item === "--minus") args.minus = rest.shift();
    else if (item === "--yes") args.yes = true;
    else if (item.startsWith("--")) throw new Error("Unknown option: " + item);
    else args.positional.push(item);
  }
  if (!["report", "files", "prune"].includes(args.command)) throw new Error("Unknown command: " + args.command);
  return args;
}

function loadFirebaseClient() {
  const root = process.env.FIREBASE_TOOLS_DIR
    || path.join(execSync("npm root -g", { encoding: "utf8", shell: true }).trim(), "firebase-tools");
  const lib = (name) => require(path.join(root, "lib", name));
  const auth = lib("auth.js");
  const { requireAuth } = lib("requireAuth.js");
  const { Client } = lib("apiv2.js");
  return async () => {
    const options = {};
    const account = auth.selectAccount(undefined, process.cwd());
    if (!account) throw new Error('Firebase CLI is not signed in. Run "firebase login" first.');
    auth.setActiveAccount(options, account);
    await requireAuth(options);
    return { client: new Client({ urlPrefix: "https://firebasehosting.googleapis.com", apiVersion: "v1beta1", auth: true }),
             email: account.user?.email || "" };
  };
}

async function listVersions(client) {
  const versions = [];
  let pageToken;
  do {
    const queryParams = { pageSize: 100, ...(pageToken ? { pageToken } : {}) };
    const response = await client.get(`/projects/${PROJECT}/sites/${SITE}/versions`, { queryParams });
    versions.push(...(response.body.versions || []));
    pageToken = response.body.nextPageToken;
  } while (pageToken);
  return versions;
}

async function listFiles(client, version) {
  const files = [];
  let pageToken;
  do {
    const queryParams = { pageSize: 1000, ...(pageToken ? { pageToken } : {}) };
    const response = await client.get(`/sites/${SITE}/versions/${versionId(version)}/files`, { queryParams });
    files.push(...(response.body.files || []).map((file) => file.path));
    pageToken = response.body.nextPageToken;
  } while (pageToken);
  return files;
}

async function liveVersionName(client) {
  const response = await client.get(`/projects/${PROJECT}/sites/${SITE}/channels/live`);
  return response.body?.release?.version?.name || "";
}

function describe(version, live) {
  const id = versionId(version);
  const user = version.createUser?.email || "";
  const source = user.startsWith("firebase-adminsdk") ? "CI" : "PC";
  return `${id.slice(0, 6)}  ${String(version.createTime || "").slice(0, 16).replace("T", " ")}  ${source}  `
    + `${String(version.fileCount || "?").padStart(4)} files  ${formatBytes(version.versionBytes).padStart(9)}`
    + `  ${version.status}${version.name === live ? "  LIVE" : ""}`;
}

async function run(argv, connect, log = console.log) {
  const args = parseArgs(argv);
  const { client, email } = await connect();
  log(`Site ${SITE} (project ${PROJECT}) as ${email || "signed-in user"}`);
  const versions = await listVersions(client);
  const live = await liveVersionName(client);
  if (args.command === "report") {
    const finalized = versions.filter((version) => version.status === "FINALIZED");
    const total = finalized.reduce((sum, version) => sum + (Number(version.versionBytes) || 0), 0);
    newestFirst(finalized).forEach((version) => log(describe(version, live)));
    log(`${finalized.length} stored versions, ${formatBytes(total)} in this site.`);
    return 0;
  }
  if (args.command === "files") {
    if (args.positional.length !== 1) throw new Error("files needs one version prefix");
    const target = matchVersion(versions, args.positional[0], live);
    let paths = await listFiles(client, target);
    if (args.minus) paths = diffPaths(paths, await listFiles(client, matchVersion(versions, args.minus, live)));
    paths.sort().forEach((item) => log(item));
    log(`${paths.length} path(s).`);
    return 0;
  }
  if (args.keep === null) throw new Error("prune needs --keep N");
  const plan = planPrune(versions, live, args.keep, args.alsoKeep.map((prefix) => matchVersion(versions, prefix, live)));
  log("Kept:");
  plan.keep.forEach((version) => log("  " + describe(version, live)));
  log(`Would delete ${plan.remove.length} version(s), about ${formatBytes(plan.bytes)}:`);
  plan.remove.forEach((version) => log("  " + describe(version, live)));
  if (!args.yes) {
    log("Dry run only. Add --yes to delete these versions permanently (no rollback to them afterwards).");
    return 0;
  }
  let deleted = 0;
  for (const version of plan.remove) {
    // Re-read live before each destructive operation. Stop on any change or
    // unavailable live pointer rather than trust the initial snapshot.
    const currentLive = await liveVersionName(client);
    if (!currentLive || currentLive !== live || version.name === currentLive) {
      throw new Error("Live version changed or could not be verified; stopped prune. Re-run dry run.");
    }
    await client.delete(`/sites/${SITE}/versions/${versionId(version)}`);
    deleted += 1;
  }
  log(`Deleted ${deleted} version(s). Storage usage in the console updates within about a day.`);
  return 0;
}

module.exports = { formatBytes, matchVersion, planPrune, diffPaths, parseArgs, run, versionId };

if (require.main === module) {
  run(process.argv.slice(2), loadFirebaseClient()).then(
    (code) => process.exit(code),
    (error) => { console.error("Error: " + (error && error.message ? error.message : error)); process.exit(1); }
  );
}
