// Explicitly labelled angle bank; never mix hidden/rear views into ArcFace.
export const HEAD_SLOTS = Object.freeze([
  ...[1,2,3].map(n=>({id:"front-"+n,yaw:0,pitch:0,label:"Tam karşı "+n})),
  ...[15,30,45,60,75,90].map(a=>({id:"right-"+a,yaw:a,pitch:0,label:"Sağ "+a+"°"})),
  ...[15,30,45,60,75,90].map(a=>({id:"left-"+a,yaw:-a,pitch:0,label:"Sol "+a+"°"})),
  ...[120,150].map(a=>({id:"rear-right-"+a,yaw:a,pitch:0,label:"Sağ arka "+a+"°"})),
  ...[120,150].map(a=>({id:"rear-left-"+a,yaw:-a,pitch:0,label:"Sol arka "+a+"°"})),
  ...[1,2].map(n=>({id:"rear-"+n,yaw:180,pitch:0,label:"Tam arka "+n})),
  ...[15,30].map(a=>({id:"above-"+a,yaw:0,pitch:a,label:"Yukarı "+a+"°"})),
  ...[15,30].map(a=>({id:"below-"+a,yaw:0,pitch:-a,label:"Aşağı "+a+"°"}))
].map(Object.freeze));
export function visibleFaceSlots(records) {
  // Rear/head-only slots are never sent through a face detector.
  return records.filter(r=>HEAD_SLOTS.some(s=>s.id===r.id&&Math.abs(s.yaw)<=75));
}
export function angularDistance(a,b) {
  const d=Math.abs(a.yaw-b.yaw)%360;
  return Math.hypot(Math.min(d,360-d),a.pitch-b.pitch);
}
export function rankHeadSlots(id, available) {
  const goal=HEAD_SLOTS.find(s=>s.id===id);
  if(!goal) return [];
  return HEAD_SLOTS.filter(s=>available.has(s.id))
    .sort((a,b)=>angularDistance(a,goal)-angularDistance(b,goal)||Number(b.id===id)-Number(a.id===id));
}
export function polygonBounds(points,width,height) {
  if(!Array.isArray(points)||points.length<3||points.length>100||!Number.isInteger(width)||!Number.isInteger(height)||width<1||height<1||
    points.some(p=>!Array.isArray(p)||p.length!==2||!p.every(Number.isFinite)||p[0]<0||p[1]<0||p[0]>width||p[1]>height)) throw Error("Geçerli kafa sınırı için en az üç nokta seç.");
  const x=Math.floor(Math.min(...points.map(p=>p[0]))),y=Math.floor(Math.min(...points.map(p=>p[1])));
  const w=Math.ceil(Math.max(...points.map(p=>p[0])))-x,h=Math.ceil(Math.max(...points.map(p=>p[1])))-y;
  const area=Math.abs(points.reduce((sum,p,i)=>{const q=points[(i+1)%points.length];return sum+p[0]*q[1]-q[0]*p[1]},0))/2;
  if(w<12||h<12||area<w*h*.12) throw Error("Kafa alanı çok küçük veya geçersiz.");
  return {x,y,w,h};
}
export function headColorOffsets(source,target,limit=24) {
  // Estimate robust channel shifts only from mutually visible pixels.
  if(source.length!==target.length||source.length%4)throw Error("Piksel boyutu uyuşmuyor.");
  const samples=[[],[],[]],step=Math.max(1,Math.floor(source.length/4/10000));
  for(let i=0;i<source.length;i+=4*step){
    if(source[i+3]<245||target[i+3]<245)continue;
    const a=source[i]+source[i+1]+source[i+2],b=target[i]+target[i+1]+target[i+2];
    if(a<45||a>720||b<45||b>720)continue;
    for(let k=0;k<3;k++)samples[k].push(target[i+k]-source[i+k]);
  }
  return samples.map(v=>{if(v.length<32)return 0;v.sort((a,b)=>a-b);return Math.max(-limit,Math.min(limit,Math.round(v[Math.floor(v.length/2)]*.5)));});
}
export function cropWindow(bounds,width,height) {
  const side=Math.min(Math.max(width,height),Math.ceil(Math.max(bounds.w,bounds.h)*1.5));
  return {x:Math.round(bounds.x+bounds.w/2-side/2),y:Math.round(bounds.y+bounds.h/2-side/2),side};
}
function database() {
  return new Promise((resolve,reject)=>{
    const req=indexedDB.open("retake-private-head-bank",1);
    req.onupgradeneeded=()=>req.result.createObjectStore("angles",{keyPath:"id"});
    req.onsuccess=()=>resolve(req.result);req.onerror=()=>reject(req.error);req.onblocked=()=>reject(Error("Başka sekmede açık."));
  });
}
async function transaction(mode,action) {
  const db=await database();
  try{return await new Promise((resolve,reject)=>{
    const tx=db.transaction("angles",mode);const req=action(tx.objectStore("angles"));
    tx.oncomplete=()=>resolve(req.result);tx.onabort=tx.onerror=()=>reject(tx.error||Error("Yerel saklama başarısız."));
  });}finally{db.close();}
}
export const readLocalHeadBank=()=>transaction("readonly",s=>s.getAll());
export function saveHeadSlot(id,blob,thumbnail=null) {
  if(!HEAD_SLOTS.some(s=>s.id===id)||!(blob instanceof Blob)||blob.size<1||blob.size>25*1024*1024) throw Error("Geçersiz referans.");
  return transaction("readwrite",s=>s.put({id,blob,thumbnail}));
}
export const deleteHeadSlot=id=>transaction("readwrite",s=>s.delete(id));
export const clearHeadBank=()=>transaction("readwrite",s=>s.clear());

const MAGIC="RETAKE-HEAD-1\n";
const MAX_SLOT_BYTES=25*1024*1024;
const MAX_MANIFEST_BYTES=16384;
const MAX_BUNDLE_BYTES=HEAD_SLOTS.length*MAX_SLOT_BYTES+MAX_MANIFEST_BYTES+32;
const TYPES=new Set(["image/jpeg","image/png","image/webp"]);
export function createHeadBundle(records) {
  if(!Array.isArray(records)||!records.length||records.length>HEAD_SLOTS.length)throw Error("Dışa aktarılacak açı yok.");
  const seen=new Set(),entries=[];
  for(const {id,blob} of records){
    if(!HEAD_SLOTS.some(s=>s.id===id)||seen.has(id)||!(blob instanceof Blob)||!TYPES.has(blob.type)||blob.size<1||blob.size>MAX_SLOT_BYTES)throw Error("Geçersiz açı kaydı.");
    seen.add(id);entries.push({id,type:blob.type,size:blob.size});
  }
  const manifest=new TextEncoder().encode(JSON.stringify({version:1,entries}));
  const header=new Uint8Array(4);new DataView(header.buffer).setUint32(0,manifest.length,false);
  return new Blob([MAGIC,header,manifest,...records.map(r=>r.blob)],{type:"application/octet-stream"});
}
export async function readHeadBundle(blob) {
  if(!(blob instanceof Blob)||blob.size>MAX_BUNDLE_BYTES||blob.size<MAGIC.length+4)throw Error("Geçersiz açı arşivi.");
  const header=await blob.slice(0,MAGIC.length+4).arrayBuffer();
  if(new TextDecoder().decode(header.slice(0,MAGIC.length))!==MAGIC)throw Error("Retake açı arşivi değil.");
  const length=new DataView(header).getUint32(MAGIC.length,false);
  if(!length||length>MAX_MANIFEST_BYTES||MAGIC.length+4+length>blob.size)throw Error("Geçersiz arşiv manifesti.");
  let offset=MAGIC.length+4+length;
  const manifest=JSON.parse(await blob.slice(MAGIC.length+4,offset).text());
  if(manifest.version!==1||!Array.isArray(manifest.entries)||!manifest.entries.length||manifest.entries.length>HEAD_SLOTS.length)throw Error("Desteklenmeyen açı arşivi.");
  const records=[],seen=new Set();
  for(const entry of manifest.entries){
    if(!entry||!HEAD_SLOTS.some(s=>s.id===entry.id)||seen.has(entry.id)||!TYPES.has(entry.type)||!Number.isInteger(entry.size)||entry.size<1||entry.size>MAX_SLOT_BYTES||offset+entry.size>blob.size)throw Error("Geçersiz veya yinelenen açı kaydı.");
    records.push({id:entry.id,blob:blob.slice(offset,offset+entry.size,entry.type)});
    seen.add(entry.id);offset+=entry.size;
  }
  if(offset!==blob.size)throw Error("Arşivde beklenmeyen veri var.");
  return records;
}
export async function replaceHeadBank(records) {
  // All decoding/validation happens before this single transaction.
  createHeadBundle(records);
  const db=await database();
  try{await new Promise((resolve,reject)=>{
    const tx=db.transaction("angles","readwrite"),store=tx.objectStore("angles");
    store.clear();
    for(const record of records)store.put(record);
    tx.oncomplete=resolve;tx.onabort=tx.onerror=()=>reject(tx.error||Error("Arşiv kaydedilemedi."));
  });}finally{db.close();}
}

 // The repository archive is read-only; local records override the same angle.
 // Never POST private device records to the repository or hosting service.
export const PUBLISHED_HEAD_BANK_URL = new URL("../head-references/bank.retakehead", import.meta.url);
const MAX_PUBLISHED_BYTES = 64 * 1024 * 1024;
export function mergeHeadBank(published, local) {
  const records = new Map();
  for (const record of published) records.set(record.id, {...record, origin:"published"});
  for (const record of local) records.set(record.id, {...record, origin:"local"});
  return HEAD_SLOTS.flatMap(slot=>records.has(slot.id)?[records.get(slot.id)]:[]);
}
export async function readPublishedHeadBank(fetcher=globalThis.fetch) {
  const response=await fetcher(PUBLISHED_HEAD_BANK_URL,{cache:"no-cache",signal:AbortSignal.timeout(15000)});
  if(response.status===404)return readPublishedHeadManifest(fetcher);
  if(!response.ok)throw Error("GitHub açı bankası HTTP "+response.status);
  if(!response.body||Number(response.headers.get("Content-Length"))>MAX_PUBLISHED_BYTES)throw Error("GitHub açı arşivi çok büyük veya okunamıyor.");
  const reader=response.body.getReader(), chunks=[];
  let total=0;
  try{
    for(;;){
      const {done,value}=await reader.read();
      if(done)break;
      total+=value.byteLength;
      if(total>MAX_PUBLISHED_BYTES){await reader.cancel();throw Error("GitHub açı arşivi 64 MB sınırını aşıyor.");}
      chunks.push(value);
    }
  }finally{reader.releaseLock();}
  return readHeadBundle(new Blob(chunks));
}
export async function loadHeadBank() {
  const [published,local]=await Promise.allSettled([readPublishedHeadBank(),readLocalHeadBank()]);
  return {
    records:mergeHeadBank(published.status==="fulfilled"?published.value:[],local.status==="fulfilled"?local.value:[]),
    publishedCount:published.status==="fulfilled"?published.value.length:0,
    publishedError:published.status==="rejected",
    localError:local.status==="rejected",
  };
}
export async function readHeadBank() {
  return (await loadHeadBank()).records;
}

export const PUBLISHED_HEAD_MANIFEST_URL = new URL("../head-references/manifest.json",import.meta.url);
export function validatePublishedHeadManifest(payload) {
  if(payload?.version!==1||!Array.isArray(payload.entries)||!payload.entries.length||payload.entries.length>HEAD_SLOTS.length)throw Error("Geçersiz GitHub açı manifesti.");
  const seen=new Set();let total=0;
  return payload.entries.map(entry=>{
    if(!entry||!HEAD_SLOTS.some(slot=>slot.id===entry.id)||seen.has(entry.id)||
      entry.file!==("video/"+entry.id+".jpg")||!Number.isInteger(entry.size)||entry.size<4||entry.size>MAX_SLOT_BYTES)throw Error("Geçersiz GitHub açı kaydı.");
    seen.add(entry.id);total+=entry.size;
    if(total>MAX_PUBLISHED_BYTES)throw Error("GitHub açı bankası 64 MB sınırını aşıyor.");
    return {id:entry.id,file:entry.file,size:entry.size};
  });
}
async function boundedPublishedBytes(response,limit) {
  if(!response.ok||!response.body||Number(response.headers.get("Content-Length"))>limit)throw Error("GitHub açı dosyası okunamadı.");
  const reader=response.body.getReader(),chunks=[];let total=0;
  try{for(;;){const {done,value}=await reader.read();if(done)break;total+=value.byteLength;if(total>limit){await reader.cancel();throw Error("GitHub açı dosyası boyutu aşıldı.");}chunks.push(value);}}
  finally{reader.releaseLock();}
  return new Blob(chunks);
}
export async function readPublishedHeadManifest(fetcher=globalThis.fetch){
  const response=await fetcher(PUBLISHED_HEAD_MANIFEST_URL,{cache:"no-cache",signal:AbortSignal.timeout(15000)});
  if(response.status===404)return [];
  const manifest=validatePublishedHeadManifest(JSON.parse(await (await boundedPublishedBytes(response,MAX_MANIFEST_BYTES)).text()));
  const records=[];
  // Small batches avoid loading all full-resolution images simultaneously.
  for(let i=0;i<manifest.length;i+=4){
    const batch=await Promise.all(manifest.slice(i,i+4).map(async entry=>{
      const result=await fetcher(new URL(entry.file,PUBLISHED_HEAD_MANIFEST_URL),{cache:"no-cache",signal:AbortSignal.timeout(20000)});
      const blob=await boundedPublishedBytes(result,entry.size);
      const start=new Uint8Array(await blob.slice(0,2).arrayBuffer()),end=new Uint8Array(await blob.slice(-2).arrayBuffer());
      if(blob.size!==entry.size||start[0]!==255||start[1]!==216||end[0]!==255||end[1]!==217)throw Error("GitHub JPEG açı dosyası geçersiz.");
      return {id:entry.id,blob:blob.slice(0,blob.size,"image/jpeg")};
    }));
    records.push(...batch);
  }
  return records;
}
