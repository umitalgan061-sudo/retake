import {readScan,readSavedScan,saveScan,deleteScan,projectScan,scanHull,fitScanHull,scanAllowed,rasterScanColors} from "./depth-scan.js";
import {HEAD_SLOTS} from "./head-bank.js";
async function parseLocal(file,name=file?.name){
  // No network access: the worker reads the local Blob and releases its
  // temporary parser allocations immediately after the result.
  if(typeof Worker==="undefined")return readScan(file,name);
  let worker;
  try{worker=new Worker(new URL("./depth-scan-worker.js",import.meta.url),{type:"module"});}
  catch{return readScan(file,name);}
  return new Promise((resolve,reject)=>{
    const finish=(callback,value)=>{clearTimeout(timer);worker.terminate();callback(value);};
    const timer=setTimeout(()=>finish(reject,Error("Tarama okuma süresi aşıldı. Dosyayı sadeleştir.")),90000);
    worker.onmessage=({data})=>data.ok?finish(resolve,data.scan):finish(reject,Error(data.error));
    worker.onerror=()=>finish(reject,Error("Tarama işçisi başlatılamadı; sayfayı güncelle."));
    worker.postMessage({file,name});
  });
}
export function mountDepthStudio({onChange,status,isBusy}){
  const $=id=>document.getElementById(id);
  const scans=new Map(),records=new Map(),ready=new Map();let loading=false;
  const kind=()=>$("scanKind").value;
  const current=()=>scans.get(kind());
  const angles=()=>({yaw:Number($("scanYaw").value),pitch:Number($("scanPitch").value),roll:Number($("scanRoll").value),flipY:$("scanFlip").checked});
  function render(){
    const c=$("scanCanvas"),ctx=c.getContext("2d");ctx.clearRect(0,0,c.width,c.height);
    const scan=current();
    for(const id of ["Yaw","Pitch","Roll"])$("scan"+id+"Value").textContent=$("scan"+id).value+"°";
    $("scanInfo").textContent=scan?scan.format+" · "+scan.count.toLocaleString("tr-TR")+" nokta · "+scan.sampled.toLocaleString("tr-TR")+" önizleme noktası":"Bu tarama yuvası boş.";
    $("scanUse").disabled=!scan||loading||isBusy();
    if(!scan){$("scanUse").checked=false;onChange();return;}
    try{
      const points=projectScan(scan,angles()),hull=scanHull(points),box={x:20,y:20,w:c.width-40,h:c.height-40},fitted=fitScanHull(hull,box);
      const minX=Math.min(...hull.map(p=>p[0])),minY=Math.min(...hull.map(p=>p[1])),maxX=Math.max(...hull.map(p=>p[0])),maxY=Math.max(...hull.map(p=>p[1]));
      const scale=Math.min(box.w/(maxX-minX),box.h/(maxY-minY)),x=box.x+(box.w-(maxX-minX)*scale)/2,y=box.y+(box.h-(maxY-minY)*scale)/2;
      points.sort((a,b)=>a[2]-b[2]);const dot=Math.max(1,Math.min(3,Math.sqrt(c.width*c.height/points.length)));
      for(const p of points){ctx.fillStyle=p[3]?"rgb("+p[3].join(",")+")":"#b3b1ab";ctx.fillRect(x+(p[0]-minX)*scale,y+(p[1]-minY)*scale,dot,dot);}
      ctx.beginPath();fitted.forEach(([a,b],i)=>i?ctx.lineTo(a,b):ctx.moveTo(a,b));ctx.closePath();ctx.strokeStyle="#ff873f";ctx.lineWidth=2;ctx.stroke();
    }catch(e){$("scanInfo").textContent=e.message;}
    onChange();
  }
  async function restore(k){
    if(ready.get(k))return;ready.set(k,true);
    try{const r=await readSavedScan(k);if(r){const parsed=await parseLocal(r.file,r.name);records.set(k,r);scans.set(k,parsed);}}catch(e){status("Tarama okunamadı: "+e.message);}
  }
  for(const [k,id] of [["face","scanFaceFile"],["head","scanHeadFile"]]){
    $(id).onchange=async()=>{
      if(isBusy()||loading||!$(id).files[0])return;loading=true;
      try{const file=$(id).files[0],parsed=await parseLocal(file);await saveScan(k,file);ready.set(k,true);records.set(k,{name:file.name,file});scans.set(k,parsed);$("scanKind").value=k;$("scanUse").checked=false;status("3B tarama cihazda kaydedildi.");}
      catch(e){status(e.message);}finally{loading=false;$(id).value="";render();}
    };
  }
  $("scanKind").onchange=async()=>{if(isBusy()||loading)return;$("scanUse").checked=false;loading=true;try{await restore(kind());}finally{loading=false;render();}};
  $("scanDelete").onclick=async()=>{if(isBusy()||loading||!confirm("Seçili 3B tarama bu cihazdan silinsin mi?"))return;loading=true;try{const k=kind();await deleteScan(k);scans.delete(k);records.delete(k);$("scanUse").checked=false;}catch(e){status(e.message);}finally{loading=false;render();}};
  $("scanDownload").onclick=()=>{if(isBusy()||loading)return;const r=records.get(kind());if(!r)return;const url=URL.createObjectURL(r.file),a=document.createElement("a");a.href=url;a.download=r.name;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);};
  for(const id of ["scanYaw","scanPitch","scanRoll","scanFlip"])$(id).oninput=()=>{if(!isBusy())render();};
  $("scanUse").onchange=()=>{if(!isBusy())onChange();};
  $("scanMatchAngle").onclick=()=>{if(isBusy())return;const slot=HEAD_SLOTS.find(s=>s.id===$("angle").value);if(!slot)return;$("scanYaw").value=slot.yaw;$("scanPitch").value=slot.pitch;$("scanRoll").value=0;render();};
  loading=true;restore(kind()).finally(()=>{loading=false;render();});
  function checkedProjection(){
    const scan=current(),slot=HEAD_SLOTS.find(s=>s.id===$("angle").value),a=angles();
    if(loading||!scan||!slot)throw Error("Önce 3B taramayı ve hedef açısını seç.");
    if(!scanAllowed(kind(),slot.yaw,slot.pitch)||!scanAllowed(kind(),a.yaw,a.pitch))throw Error("Bu açı için tam kafa taraması kullan.");
    return projectScan(scan,a);
  }
  return {
    active:()=>$("scanUse").checked===true,
    guide(bounds){return fitScanHull(scanHull(checkedProjection()),bounds);},
    colored(bounds){
      const scale=Math.min(1,384/Math.max(bounds.w,bounds.h));
      const w=Math.max(12,Math.round(bounds.w*scale)),h=Math.max(12,Math.round(bounds.h*scale));
      return rasterScanColors(checkedProjection(),w,h);
    }
  };
}
