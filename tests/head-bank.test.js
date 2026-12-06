import test from "node:test";
import assert from "node:assert/strict";
import {HEAD_SLOTS,visibleFaceSlots,angularDistance,rankHeadSlots,polygonBounds,cropWindow,headColorOffsets,createHeadBundle,readHeadBundle,mergeHeadBank,readPublishedHeadBank,PUBLISHED_HEAD_BANK_URL,parsePublishedHeadManifest,PUBLISHED_HEAD_MANIFEST_URL} from "../src/head-bank.js";
test("separate 25 slots cover front, profiles, rear and pitch",()=>{assert.equal(HEAD_SLOTS.length,25);assert.equal(new Set(HEAD_SLOTS.map(s=>s.id)).size,25);assert.equal(angularDistance({yaw:180,pitch:0},{yaw:-150,pitch:0}),30);assert.equal(rankHeadSlots("rear-1",new Set(["front-1","rear-left-150","rear-2"]))[0].id,"rear-2");assert.equal(rankHeadSlots("front-2",new Set(["front-1","front-2"]))[0].id,"front-2");});
test("manual head area rejects invalid points and degenerate regions",()=>{assert.deepEqual(polygonBounds([[10,10],[50,10],[50,60],[10,60]],100,100),{x:10,y:10,w:40,h:50});for(const p of [[[0,0],[1,1],[2,2]],[[0,0],[20,20],[120,30]],[[0,0],[50,50],[100,100]]])assert.throws(()=>polygonBounds(p,100,100));assert.equal(cropWindow({x:0,y:0,w:40,h:50},100,100).side,75);});

test("local color adjustment ignores protected pixels and limits shifts",()=>{const a=new Uint8ClampedArray(400),b=new Uint8ClampedArray(400);for(let i=0;i<400;i+=4){a.set([80,100,120,255],i);b.set([200,120,100,255],i);}assert.deepEqual(headColorOffsets(a,b),[24,10,-10]);b.fill(0);assert.deepEqual(headColorOffsets(a,b),[0,0,0]);});

test("private bank bundle preserves exact bytes and rejects duplicates/trailing bytes",async()=>{const records=[{id:"rear-1",blob:new Blob(["abc"],{type:"image/jpeg"})},{id:"left-90",blob:new Blob(["xyz"],{type:"image/png"})}];const bundle=createHeadBundle(records);const result=await readHeadBundle(bundle);assert.equal(result[0].id,"rear-1");assert.equal(await result[1].blob.text(),"xyz");assert.throws(()=>createHeadBundle([records[0],records[0]]));await assert.rejects(readHeadBundle(new Blob([bundle,"x"])));await assert.rejects(readHeadBundle(bundle.slice(0,bundle.size-1)));});

test("rear and full profile head slots are excluded from face bank",()=>{const r=visibleFaceSlots([{id:"rear-1"},{id:"left-90"},{id:"left-75"},{id:"front-2"},{id:"above-15"}]);assert.deepEqual(r.map(x=>x.id),["left-75","front-2","above-15"]);});

test("published angles merge with device records without overwriting them",()=>{
  const a={id:"front-1",blob:new Blob(["published"],{type:"image/jpeg"})};
  const b={id:"left-45",blob:new Blob(["side"],{type:"image/jpeg"})};
  const local={...a,blob:new Blob(["local"],{type:"image/jpeg"})};
  const merged=mergeHeadBank([a,b],[local]);
  assert.deepEqual(merged.map(r=>[r.id,r.origin]),[["front-1","local"],["left-45","published"]]);
  assert.equal(merged[0].blob,local.blob);
  assert.equal(merged[1].blob,b.blob);
});
test("repository archive uses fixed relative URL and validates complete bundle",async()=>{
  const records=[{id:"front-1",blob:new Blob(["abc"],{type:"image/jpeg"})}];
  const result=await readPublishedHeadBank(async(url,options)=>{
    assert.equal(url.href,PUBLISHED_HEAD_BANK_URL.href);
    assert.equal(options.cache,"no-cache");
    return new Response(createHeadBundle(records));
  });
  assert.equal(result.length,1);
  assert.equal(await result[0].blob.text(),"abc");
  assert.deepEqual(await readPublishedHeadBank(async()=>new Response(null,{status:404})),[]);
  await assert.rejects(readPublishedHeadBank(async()=>new Response("invalid")));
  await assert.rejects(readPublishedHeadBank(async()=>new Response("x",{headers:{"Content-Length":String(65*1024*1024)}})));
  await assert.rejects(readPublishedHeadBank(async()=>new Response(null,{status:503})));
});

test("individual published video JPEGs work when no binary archive exists",async()=>{
  const data=new Uint8Array([255,216,255,224,255,217]);
  const entry={id:"rear-1",file:"video-5487-rear-1.jpeg",size:data.length};
  const calls=[];
  const result=await readPublishedHeadBank(async(url)=>{
    calls.push(url.href);
    if(url.href===PUBLISHED_HEAD_BANK_URL.href)return new Response(null,{status:404});
    if(url.href===PUBLISHED_HEAD_MANIFEST_URL.href)return Response.json({version:1,entries:[entry]});
    assert.equal(url.href,new URL(entry.file,PUBLISHED_HEAD_MANIFEST_URL).href);
    return new Response(data);
  });
  assert.equal(calls.length,3);
  assert.equal(result[0].id,"rear-1");
  assert.equal(result[0].blob.type,"image/jpeg");
  assert.deepEqual(new Uint8Array(await result[0].blob.arrayBuffer()),data);
  for(const bad of [{...entry,file:"../private.jpeg"},{...entry,id:"unknown"},{...entry,size:-1}]){
    assert.throws(()=>parsePublishedHeadManifest({version:1,entries:[bad]}));
  }
  assert.throws(()=>parsePublishedHeadManifest({version:1,entries:[entry,entry]}));
  await assert.rejects(readPublishedHeadBank(async(url)=>url.href===PUBLISHED_HEAD_BANK_URL.href?new Response(null,{status:404}):url.href===PUBLISHED_HEAD_MANIFEST_URL.href?Response.json({version:1,entries:[entry]}):new Response(new Uint8Array(data.length))));
});

test("one missing or truncated JPEG does not discard the other valid published angles",async()=>{
  const valid=new Uint8Array([255,216,255,224,255,217]);
  const entries=[{id:"front-1",file:"good.jpeg",size:valid.length},{id:"left-15",file:"missing.jpeg",size:valid.length},{id:"right-15",file:"broken.jpeg",size:valid.length}];
  const records=await readPublishedHeadBank(async url=>{
    if(url.href===PUBLISHED_HEAD_BANK_URL.href)return new Response(null,{status:404});
    if(url.href===PUBLISHED_HEAD_MANIFEST_URL.href)return Response.json({version:1,entries});
    if(url.pathname.endsWith("/good.jpeg"))return new Response(valid);
    if(url.pathname.endsWith("/broken.jpeg"))return new Response(new Uint8Array([255,216,255,224,0,0]));
    return new Response(null,{status:503});
  });
  assert.deepEqual(records.map(r=>r.id),["front-1"]);
});
