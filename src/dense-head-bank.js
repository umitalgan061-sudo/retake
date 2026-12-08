import { HEAD_SLOTS, angularDistance } from "./head-bank.js";
export const DENSE_MANIFEST_URL=new URL("../head-references/dense/manifest.json",import.meta.url);
const MAX_FRAME=2*1024*1024, MAX_MANIFEST=65536, MAX_COUNT=256, MAX_SELECTION=8;
const visible=new Set(HEAD_SLOTS.filter(s=>Math.abs(s.yaw)<=75).map(s=>s.id));
export function parseDenseManifest(data){
  if(data?.version!==1||!Array.isArray(data.entries)||data.entries.length<1||data.entries.length>MAX_COUNT)throw Error("Geçersiz ek açı kataloğu.");
  const files=new Set(),hashes=new Set();
  return data.entries.map(e=>{
    if(!e||!HEAD_SLOTS.some(s=>s.id===e.slot)||typeof e.file!=="string"||!/^frame-[0-9]{4}\.jpeg$/.test(e.file)||files.has(e.file)||
      typeof e.sha256!=="string"||!/^[a-f0-9]{64}$/.test(e.sha256)||hashes.has(e.sha256)||
      !Number.isInteger(e.size)||e.size<4||e.size>MAX_FRAME||
      !Number.isFinite(e.sharpness)||e.sharpness<0||!Number.isFinite(e.timeApproxSeconds)||e.timeApproxSeconds<0||
      !Number.isInteger(e.width)||!Number.isInteger(e.height)||Math.min(e.width,e.height)<100||Math.max(e.width,e.height)>8192)throw Error("Geçersiz ek açı kaydı.");
    files.add(e.file);hashes.add(e.sha256);
    return {file:e.file,slot:e.slot,sha256:e.sha256,size:e.size,sharpness:e.sharpness,timeApproxSeconds:e.timeApproxSeconds};
  });
}
export function selectDenseFrames(entries,slot,limit=4,{faceOnly=true}={}){
  if(!HEAD_SLOTS.some(s=>s.id===slot)||(faceOnly&&!visible.has(slot)))return [];
  const goal=HEAD_SLOTS.find(s=>s.id===slot),cap=Math.min(MAX_SELECTION,Math.max(0,Math.floor(limit)||0));
  const slots=new Map(HEAD_SLOTS.map(s=>[s.id,s]));
  const ranked=entries.filter(e=>!faceOnly||visible.has(e.slot)).map(e=>({entry:e,distance:angularDistance(goal,slots.get(e.slot))}))
    .filter(e=>e.distance<=30).sort((a,b)=>a.distance-b.distance||b.entry.sharpness-a.entry.sharpness||a.entry.file.localeCompare(b.entry.file));
  const selected=[],deferred=[];
  for(const {entry} of ranked){
    if(selected.some(s=>Math.abs(s.timeApproxSeconds-entry.timeApproxSeconds)<0.22))deferred.push(entry);
    else if(selected.length<cap)selected.push(entry);
  }
  return selected.concat(deferred).slice(0,cap);
}
async function bounded(response,limit){
  if(!response.ok||!response.body||Number(response.headers.get("Content-Length"))>limit)throw Error("Ek açı okunamadı.");
  const reader=response.body.getReader(),chunks=[];let n=0;
  try{for(;;){const {done,value}=await reader.read();if(done)break;n+=value.byteLength;if(n>limit){await reader.cancel();throw Error("Ek açı boyut sınırı.");}chunks.push(value);}}
  finally{reader.releaseLock();}
  return new Blob(chunks);
}
export async function readDenseCandidates(slot,fetcher=globalThis.fetch,{faceOnly=true,limit=4}={}){
  if(!HEAD_SLOTS.some(s=>s.id===slot)||(faceOnly&&!visible.has(slot)))return [];
  const options=()=>({cache:"no-cache",signal:AbortSignal.timeout(10000)});
  const response=await fetcher(DENSE_MANIFEST_URL,options());
  if(response.status===404)return [];
  const entries=selectDenseFrames(parseDenseManifest(JSON.parse(await (await bounded(response,MAX_MANIFEST)).text())),slot,limit,{faceOnly});
  const settled=await Promise.allSettled(entries.map(async e=>{
    const blob=await bounded(await fetcher(new URL(e.file,DENSE_MANIFEST_URL),options()),e.size);
    const bytes=new Uint8Array(await blob.arrayBuffer());
    if(bytes.length!==e.size||bytes[0]!==255||bytes[1]!==216||bytes[2]!==255||bytes.at(-2)!==255||bytes.at(-1)!==217)throw Error("Ek açı JPEG doğrulaması başarısız.");
    const hash=Array.from(new Uint8Array(await globalThis.crypto.subtle.digest("SHA-256",bytes)),x=>x.toString(16).padStart(2,"0")).join("");
    if(hash!==e.sha256)throw Error("Ek açı SHA-256 uyuşmuyor.");
    return {id:e.slot,file:e.file,blob:new Blob([bytes],{type:"image/jpeg"}),origin:"dense",sha256:e.sha256};
  }));
  return settled.flatMap(x=>x.status==="fulfilled"?[x.value]:[]);
}
