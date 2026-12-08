import test from "node:test";
import assert from "node:assert/strict";
import { readJobWithRetry, readJobStatus, readJobResult, isRetryableJobStatus } from "../src/job-delivery.js";
const json = (status, data) => new Response(JSON.stringify(data), { status });
const options = { sleep: async () => {}, timeoutMs: 1000 };
test("reconnects across network and server errors without resubmission", async () => {
  let attempts = 0;
  const calls = [];
  const job = await readJobWithRetry(async () => {
    attempts++;
    if (attempts === 1) throw new TypeError("Failed to fetch");
    if (attempts < 10) return json(503, {});
    return json(200, {status:"done"});
  }, readJobStatus, {...options, onReconnect: n => calls.push(n)});
  assert.equal(job.status, "done");
  assert.equal(attempts, 10);
  assert.equal(calls.length, 9);
});
test("authentication, expiration and actual engine errors are terminal", async () => {
  for (const status of [401,403,404]) {
    let attempts = 0;
    await assert.rejects(readJobWithRetry(async () => {attempts++;return json(status,{error:"terminal"});},readJobStatus,options), /terminal/);
    assert.equal(attempts,1);
  }
  await assert.rejects(readJobWithRetry(async () => json(200,{status:"error",error:"no face"}),readJobStatus,options), /no face/);
});
test("result is retried if body transfer fails after headers", async () => {
  let attempts=0;
  const result=await readJobWithRetry(async () => {
    if (++attempts===1) return {ok:true,blob:async()=>{throw new TypeError("connection lost");}};
    return new Response(new Uint8Array([1,2,3]),{headers:{"Content-Type":"image/png","X-Retake-Ultra":"on"}});
  },readJobResult,options);
  assert.equal(attempts,2);
  assert.equal(result.blob.size,3);
  assert.equal(result.response.headers.get("X-Retake-Ultra"),"on");
});
test("reconnect budget stops repeated failures, not long running jobs", async () => {
  let now=0;
  await assert.rejects(readJobWithRetry(async()=>{throw new Error("offline");},readJobStatus,{...options,now:()=>now,sleep:async ms=>{now+=ms;},reconnectMs:2000}),/bağlantı uzun süre/);
  assert.equal(isRetryableJobStatus(429),true);
  assert.equal(isRetryableJobStatus(404),false);
});
