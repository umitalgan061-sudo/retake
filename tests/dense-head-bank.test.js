import test from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import {parseDenseManifest,selectDenseFrames,readDenseCandidates,DENSE_MANIFEST_URL} from "../src/dense-head-bank.js";
const bytes=new Uint8Array([255,216,255,224,255,217]);
const hash=createHash("sha256").update(bytes).digest("hex");
const entry={file:"frame-0001.jpeg",slot:"right-30",size:bytes.length,sha256:hash,sharpness:20,timeApproxSeconds:2,width:2112,height:1912};
test("dense manifest rejects unsafe paths, duplicate content and invalid dimensions",()=>{
  assert.equal(parseDenseManifest({version:1,entries:[entry]})[0].slot,"right-30");
  for(const bad of [{...entry,file:"../x.jpeg"},{...entry,slot:"unknown"},{...entry,width:0},{...entry,sha256:"x"},{...entry,size:3*1024*1024}])
    assert.throws(()=>parseDenseManifest({version:1,entries:[bad]}));
  assert.throws(()=>parseDenseManifest({version:1,entries:[entry,{...entry,file:"frame-0002.jpeg"}]}));
});
test("selection prioritizes matching angle and excludes rear, bounded to four",()=>{
  const entries=[{...entry,slot:"rear-1",sharpness:1000},{...entry,slot:"right-45",sharpness:100,timeApproxSeconds:3},{...entry,sharpness:30,timeApproxSeconds:1.5},entry];
  assert.deepEqual(selectDenseFrames(entries,"right-30",99).map(e=>e.sharpness),[30,20,100]);
  assert.deepEqual(selectDenseFrames(entries,"rear-1"),[]);
});
test("optional catalog handles absence, valid JPEG and corrupt bytes",async()=>{
  assert.deepEqual(await readDenseCandidates("right-30",async()=>new Response(null,{status:404})),[]);
  const get=payload=>async url=>url.href===DENSE_MANIFEST_URL.href?Response.json({version:1,entries:[entry]}):new Response(payload);
  assert.equal((await readDenseCandidates("right-30",get(bytes)))[0].blob.type,"image/jpeg");
  const corrupt=bytes.slice();corrupt[3]=225;
  assert.deepEqual(await readDenseCandidates("right-30",get(corrupt)),[]);
});

test("dense selection excludes distant angles and prefers distinct moments",()=>{
  const rows=[{...entry,file:"frame-0001.jpeg",sharpness:50,timeApproxSeconds:2},
    {...entry,file:"frame-0002.jpeg",sharpness:49,timeApproxSeconds:2.05},
    {...entry,file:"frame-0003.jpeg",sharpness:40,timeApproxSeconds:2.5},
    {...entry,file:"frame-0004.jpeg",slot:"left-75",sharpness:1000,timeApproxSeconds:16},
    {...entry,file:"frame-0005.jpeg",slot:"right-45",sharpness:30,timeApproxSeconds:3}];
  assert.deepEqual(selectDenseFrames(rows,"right-30",3).map(e=>e.file),["frame-0001.jpeg","frame-0003.jpeg","frame-0005.jpeg"]);
  assert.equal(selectDenseFrames(rows,"right-30",0).length,0);
});

test("maximum quality can inspect eight bounded nearby video moments",()=>{
  const rows=Array.from({length:10},(_,i)=>({...entry,file:`frame-${String(i+1).padStart(4,"0")}.jpeg`,sharpness:100-i,timeApproxSeconds:i}));
  assert.equal(selectDenseFrames(rows,"right-30",99).length,8);
});

test("full head studio mode accepts rear frames without exposing them to face-only pipeline",async()=>{
  const rear={...entry,slot:"rear-1"};
  const get=async url=>url.href===DENSE_MANIFEST_URL.href?Response.json({version:1,entries:[rear]}):new Response(bytes);
  assert.deepEqual(selectDenseFrames([rear],"rear-2"),[]);
  assert.deepEqual(selectDenseFrames([rear],"rear-2",4,{faceOnly:false}),[rear]);
  assert.deepEqual(await readDenseCandidates("rear-2",get),[]);
  const rows=await readDenseCandidates("rear-2",get,{faceOnly:false});
  assert.equal(rows.length,1);
  assert.equal(rows[0].id,"rear-1");
  assert.equal(rows[0].file,entry.file);
  assert.deepEqual(selectDenseFrames([rear],"unknown",4,{faceOnly:false}),[]);
});

test("published dense bank integrity and bounded front/rear coverage",()=>{
  const dir=new URL("../head-references/dense/",import.meta.url);
  const entries=parseDenseManifest(JSON.parse(readFileSync(new URL("manifest.json",dir),"utf8")));
  assert.ok(entries.length>=93);
  for(const e of entries){
    const data=readFileSync(new URL(e.file,dir));
    assert.equal(data.length,e.size);
    assert.equal(createHash("sha256").update(data).digest("hex"),e.sha256);
  }
  assert.ok(selectDenseFrames(entries,"front-1").length>0);
  assert.equal(selectDenseFrames(entries,"rear-1").length,0);
  assert.ok(selectDenseFrames(entries,"rear-1",4,{faceOnly:false}).length>0);
});
test("head studio explicitly opts in and exposes the supplemental picker",()=>{
  const html=readFileSync(new URL("../head-studio.html",import.meta.url),"utf8");
  const js=readFileSync(new URL("../src/head-studio.js",import.meta.url),"utf8");
  assert.match(html,/id="denseButton"/);
  assert.match(js,/readDenseCandidates\(angle,globalThis\.fetch,\{faceOnly:false\}\)/);
  assert.match(js,/denseSources\.get\(id\)\?\.blob\|\|bank\.get\(id\)/);
});
