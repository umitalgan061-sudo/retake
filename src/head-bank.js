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
export const readHeadBank=()=>transaction("readonly",s=>s.getAll());
export function saveHeadSlot(id,blob) {
  if(!HEAD_SLOTS.some(s=>s.id===id)||!(blob instanceof Blob)||blob.size<1||blob.size>25*1024*1024) throw Error("Geçersiz referans.");
  return transaction("readwrite",s=>s.put({id,blob}));
}
export const deleteHeadSlot=id=>transaction("readwrite",s=>s.delete(id));
export const clearHeadBank=()=>transaction("readwrite",s=>s.clear());
