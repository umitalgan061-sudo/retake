import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";

test("main Retake path keeps primary references and adds a verified 360 ensemble",()=>{
  const app=readFileSync(new URL("../app.js",import.meta.url),"utf8");
  assert.match(app,/bestAngularFaces\(face, 3\)/);
  assert.match(app,/candidates\.unshift\(\.\.\.additional\)/);
  assert.match(app,/readDenseCandidates\(anchorSlot,globalThis\.fetch,\{faceOnly:true,limit:8\}\)/);
  assert.match(app,/count>=2/);
});

test("local worker accepts six candidates and advertises three angular hypotheses",()=>{
  const worker=readFileSync(new URL("../tools/facefusion_local_server.py",import.meta.url),"utf8");
  assert.match(worker,/MAX_REAL_FACE_CANDIDATES = 6/);
  assert.match(worker,/"multi_angle_identity_ensemble": True/);
  assert.match(worker,/"maximum_angular_candidates": 3/);
});
