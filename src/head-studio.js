import {HEAD_SLOTS,rankHeadSlots,angularDistance,polygonBounds,cropWindow,headColorOffsets,loadHeadBank,saveHeadSlot,deleteHeadSlot,clearHeadBank,createHeadBundle,readHeadBundle,replaceHeadBank} from "./head-bank.js";
import {validateImageFile,validateImageDimensions} from "./core.js";
import {loadEngineSettings,engineHeaders} from "./engine.js";
import {mountDepthStudio} from "./depth-studio.js";
import {readDenseCandidates} from "./dense-head-bank.js";
const $=id=>document.getElementById(id);
const bank=new Map(), thumbnails=new Map(), origins=new Map(), denseSources=new Map(), target={image:null,points:[],canvas:$("targetCanvas")}, source={image:null,points:[],canvas:$("sourceCanvas")};
let resultReady=false,busy=false,sourceVersion=0,targetVersion=0,targetLoading=false,sourceLoading=false,depthGuide=null;
const status=message=>$("status").textContent=message;
function canvas(w,h){const c=document.createElement("canvas");c.width=w;c.height=h;return c;}
async function decode(blob){const url=URL.createObjectURL(blob);try{const image=new Image();image.src=url;await image.decode();const v=validateImageDimensions(image.naturalWidth,image.naturalHeight);if(!v.valid)throw Error(v.reason);return image;}finally{URL.revokeObjectURL(url);}}
async function fileImage(file){const v=validateImageFile(file);if(!v.valid)throw Error(v.reason);return decode(file);}
async function thumbnail(image){const scale=Math.min(1,180/Math.max(image.width,image.height)),c=canvas(Math.round(image.width*scale),Math.round(image.height*scale));c.getContext("2d").drawImage(image,0,0,c.width,c.height);return new Promise((resolve,reject)=>c.toBlob(b=>b?resolve(b):reject(Error("Önizleme hazırlanamadı.")),"image/jpeg",.75));}
function polygon(ctx,points){ctx.beginPath();points.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y));ctx.closePath();}
function preview(view){const c=view.canvas;if(!view.image){c.width=1;c.height=1;return;}const im=view.image,scale=Math.min(1,800/Math.max(im.width,im.height));c.width=Math.round(im.width*scale);c.height=Math.round(im.height*scale);const ctx=c.getContext("2d");ctx.drawImage(im,0,0,c.width,c.height);ctx.save();ctx.scale(c.width/im.width,c.height/im.height);if(view.points.length){polygon(ctx,view.points);ctx.strokeStyle="#ff873f";ctx.lineWidth=2/scale;ctx.stroke();for(const [x,y] of view.points){ctx.beginPath();ctx.arc(x,y,3/scale,0,Math.PI*2);ctx.fillStyle="#ff873f";ctx.fill();}}if(view===target&&depthGuide?.active()&&view.points.length>=3){try{const b=polygonBounds(view.points,im.width,im.height);polygon(ctx,depthGuide.guide(b));ctx.strokeStyle="#47b8ff";ctx.lineWidth=2/scale;ctx.stroke();}catch{}}ctx.restore();}
function invalidate(){resultReady=false;$("download").disabled=true;}
function option(slot){const o=document.createElement("option");o.value=slot.id;o.textContent=slot.label;return o;}
let thumbs=[];
function renderBank(){thumbs.forEach(u=>URL.revokeObjectURL(u));thumbs=[];$("slots").replaceChildren();$("coverage").textContent=bank.size+"/25";
 for(const s of HEAD_SLOTS){const box=document.createElement("div");box.className="slot";const label=document.createElement("strong");label.textContent=s.label+(origins.get(s.id)==="published"?" · GitHub":origins.get(s.id)==="local"?" · Cihaz":"");box.append(label);
 if(thumbnails.has(s.id)){const img=new Image(),url=URL.createObjectURL(thumbnails.get(s.id));thumbs.push(url);img.src=url;img.alt=s.label;box.append(img);}
 const input=document.createElement("input");input.type="file";input.accept="image/jpeg,image/png,image/webp";input.setAttribute("aria-label",s.label+" fotoğrafı");
 input.onchange=async()=>{if(busy||!input.files[0])return;busy=true;try{const file=input.files[0],image=await fileImage(file);if(Math.min(image.width,image.height)<480)throw Error("En az 480 piksel kısa kenar gerekli.");
 // Retain full original pixels; no upload or public manifest mutation.
 const thumb=await thumbnail(image);await saveHeadSlot(s.id,file,thumb);bank.set(s.id,file);thumbnails.set(s.id,thumb);origins.set(s.id,"local");renderBank();await refreshSource();status("Açı kaydedildi: "+s.label);
 }catch(e){status(e.message);}finally{busy=false;input.value="";}};box.append(input);
 if(origins.get(s.id)==="local"){const b=document.createElement("button");b.textContent="Yerel kaydı kaldır";b.onclick=async()=>{if(busy||!confirm(s.label+" kaldır?"))return;busy=true;try{await deleteHeadSlot(s.id);await reloadBank();}catch(e){status(e.message);}finally{busy=false;}};box.append(b);}
 $("slots").append(box);}}
async function refreshSource(){denseSources.clear();$("denseNote").textContent="";const ranked=rankHeadSlots($("angle").value,new Set(bank.keys()));$("source").replaceChildren(...ranked.map(option));await loadSource();}
function currentSourceSlot(){const id=$("source").value;return HEAD_SLOTS.find(s=>s.id===(denseSources.get(id)?.id||id));}
$("denseButton").onclick=async()=>{
  if(busy||sourceLoading)return;
  busy=true;$("denseButton").disabled=true;const angle=$("angle").value;
  const controls=[$("angle"),$("source")];controls.forEach(e=>e.disabled=true);
  try{
    const rows=await readDenseCandidates(angle,globalThis.fetch,{faceOnly:false});
    if($("angle").value!==angle)return;
    // Keep primary options and all local records; only replace supplemental options.
    const previous=$("source").value;
    for(const opt of [...$("source").options])if(denseSources.has(opt.value))opt.remove();
    denseSources.clear();
    for(const [i,row] of rows.entries()){
      const key="dense:"+row.file,slot=HEAD_SLOTS.find(s=>s.id===row.id);
      if(!slot)continue;
      denseSources.set(key,row);
      const o=document.createElement("option");o.value=key;o.textContent=slot.label+" · Video "+(i+1);$("source").append(o);
    }
    $("denseNote").textContent=denseSources.size?denseSources.size+" doğrulanmış ek video karesi hazır. Kaynağı listeden seçebilirsin.":"Bu açı için doğrulanmış ek kare bulunamadı; ana banka kullanılabilir.";
    if([...$("source").options].some(o=>o.value===previous))$("source").value=previous;
    else if(!$("source").value&&denseSources.size)$("source").value=denseSources.keys().next().value;
    if($("source").value!==previous||!source.image)await loadSource();
  }catch(e){$("denseNote").textContent="Ek kareler okunamadı; ana referanslar korunuyor.";}
  finally{controls.forEach(e=>e.disabled=false);$("denseButton").disabled=false;busy=false;}
};
async function loadSource(){const token=++sourceVersion;sourceLoading=true;source.image=null;source.points=[];invalidate();preview(source);
 const id=$("source").value,slot=currentSourceSlot(),goal=HEAD_SLOTS.find(s=>s.id===$("angle").value);
 $("angleNote").textContent=slot&&goal?"Açı farkı: "+Math.round(angularDistance(slot,goal))+"° (elle etiketlenmiş).":"Bu açı için önce referans yükle.";
 try{const blob=denseSources.get(id)?.blob||bank.get(id);if(blob){const im=await decode(blob);if(token!==sourceVersion)return;source.image=im;preview(source);}}catch(e){status(e.message);}finally{if(token===sourceVersion)sourceLoading=false;}}
for(const s of HEAD_SLOTS)$("angle").append(option(s));
$("angle").onchange=()=>{if(!busy){refreshSource();preview(target);}};$("source").onchange=()=>{if(!busy)loadSource();};
$("targetFile").onchange=async()=>{if(busy||!$("targetFile").files[0])return;const token=++targetVersion;targetLoading=true;target.image=null;target.points=[];invalidate();preview(target);try{const im=await fileImage($("targetFile").files[0]);if(token!==targetVersion)return;target.image=im;target.points=[];invalidate();preview(target);}catch(e){status(e.message);}finally{if(token===targetVersion)targetLoading=false;}};
for(const [view,id] of [[target,"resetTarget"],[source,"resetSource"]]){view.canvas.onclick=e=>{if(busy||!view.image||view.points.length>=100)return;const r=view.canvas.getBoundingClientRect();view.points.push([Math.min(view.image.width,Math.max(0,(e.clientX-r.left)/r.width*view.image.width)),Math.min(view.image.height,Math.max(0,(e.clientY-r.top)/r.height*view.image.height))]);invalidate();preview(view);};$(id).onclick=()=>{if(!busy){view.points=[];invalidate();preview(view);}};}
$("clearBank").onclick=async()=>{if(busy||!confirm("Yalnız bu cihazdaki 25 ek açı silinsin mi?"))return;busy=true;try{await clearHeadBank();await reloadBank();}catch(e){status(e.message);}finally{busy=false;}};
function bounds(view){if(targetLoading||sourceLoading)throw Error("Fotoğrafın yüklenmesi tamamlanmadı.");if(!view.image)throw Error("Hedef ve kaynak fotoğrafı seç.");return polygonBounds(view.points,view.image.width,view.image.height);}
function crop(view,b,masked=false){const c=canvas(b.w,b.h),ctx=c.getContext("2d");if(masked){polygon(ctx,view.points.map(([x,y])=>[x-b.x,y-b.y]));ctx.clip();}ctx.drawImage(view.image,-b.x,-b.y);return c;}
function maskWithin(c,points,b,feather,strength){const m=canvas(c.width,c.height),ctx=m.getContext("2d");polygon(ctx,points.map(([x,y])=>[x-b.x,y-b.y]));ctx.fill();const soft=canvas(c.width,c.height),s=soft.getContext("2d");s.filter="blur("+feather+"px)";s.drawImage(m,0,0);s.filter="none";s.globalCompositeOperation="destination-in";s.drawImage(m,0,0);const out=c.getContext("2d");out.globalCompositeOperation="destination-in";out.globalAlpha=strength;out.drawImage(soft,0,0);out.globalAlpha=1;out.globalCompositeOperation="source-over";}
function harmonize(patch,b){if(!$("harmonize").checked)return;const ctx=patch.getContext("2d",{willReadFrequently:true}),pixels=ctx.getImageData(0,0,b.w,b.h),targetPixels=crop(target,b,true).getContext("2d").getImageData(0,0,b.w,b.h),offsets=headColorOffsets(pixels.data,targetPixels.data);for(let i=0;i<pixels.data.length;i+=4)if(pixels.data[i+3])for(let k=0;k<3;k++)pixels.data[i+k]+=offsets[k];ctx.putImageData(pixels,0,0);}
function finish(patch,b){if(depthGuide?.active()){const guide=depthGuide.guide(b);maskWithin(patch,guide,b,Math.max(1,Math.min(b.w,b.h)*.025),1);}const r=$("result");r.width=target.image.width;r.height=target.image.height;const ctx=r.getContext("2d");ctx.drawImage(target.image,0,0);maskWithin(patch,target.points,b,Math.max(1,Math.min(b.w,b.h)*Number($("feather").value)/100),Number($("strength").value)/100);ctx.drawImage(patch,b.x,b.y);resultReady=true;$("download").disabled=false;status("Aday hazır. Yüz görünmüyorsa kimlik otomatik doğrulanmış değildir.");}
function assertAngle(){const a=HEAD_SLOTS.find(s=>s.id===$("angle").value),b=currentSourceSlot();if(!a||!b||angularDistance(a,b)>35)throw Error("Açı farkı 35° üzerinde. Daha yakın açı yükle.");}
$("direct").onclick=()=>{if(busy)return;try{invalidate();assertAngle();const a=bounds(target),b=bounds(source);if(Math.max(a.w/a.h/(b.w/b.h),b.w/b.h/(a.w/a.h))>1.45)throw Error("Kafa oranları çok farklı; sınırı düzelt veya başka açı seç.");const patch=canvas(a.w,a.h);patch.getContext("2d").drawImage(crop(source,b,true),0,0,a.w,a.h);harmonize(patch,a);finish(patch,a);}catch(e){status(e.message);}};
$("scanCandidate").onclick=()=>{if(busy)return;try{
  invalidate();if(!target.image||targetLoading)throw Error("Hedef fotoğrafı seç.");
  const b=polygonBounds(target.points,target.image.width,target.image.height);
  if(!depthGuide)throw Error("3B tarama henüz hazır değil.");
  if(!confirm("3B tarama yönü hedef fotoğrafla uyumlu mu? Renkli nokta bulutundan deneysel aday oluşturulsun mu?"))return;
  const rendered=depthGuide.colored(b),c=canvas(rendered.width,rendered.height);
  c.getContext("2d").putImageData(new ImageData(rendered.rgba,rendered.width,rendered.height),0,0);
  const patch=canvas(b.w,b.h);patch.getContext("2d").drawImage(c,0,0,b.w,b.h);harmonize(patch,b);finish(patch,b);
  status("Renkli tarama adayı · ölçülen siluet doluluğu %"+Math.round(rendered.coverage*100)+" · kimlik doğrulanmadı, gözle kontrol et.");
}catch(e){status(e.message);}};
function square(view,b){const win=cropWindow(b,view.image.width,view.image.height),c=canvas(512,512),ctx=c.getContext("2d");ctx.fillStyle="#888";ctx.fillRect(0,0,512,512);const scale=512/win.side;ctx.drawImage(view.image,-win.x*scale,-win.y*scale,view.image.width*scale,view.image.height*scale);return {c,win};}
$("gpu").onclick=async()=>{if(busy)return;let controls=[];try{invalidate();assertAngle();const a=bounds(target),b=bounds(source),engine=loadEngineSettings(localStorage);if(engine.remote)throw Error("Bu deneysel GPU yolu yalnız bilgisayarda doğrudan yerel motorla çalışır.");if(!confirm("İki kafa kırpımı bu bilgisayardaki yerel FLUX motoruna gönderilsin mi?"))return;
 busy=true;controls=[...document.querySelectorAll("button,input,select")].filter(x=>!x.disabled);controls.forEach(x=>x.disabled=true);status("Yerel FLUX adayı işleniyor…");
 const health=await fetch(engine.origin+"/health",{headers:engineHeaders(engine),signal:AbortSignal.timeout(6000)});if(!health.ok)throw Error("Yerel motor hazır değil.");const info=await health.json();if(info.head_view_route!==true||info.head_view_mask_guard!==true)throw Error("Önce Retake yerel motorunu güncelle.");if(!info.nim_editors_configured?.includes("retake-local/flux2-klein-4b"))throw Error("Yerel FLUX.2 Klein kurulumu gerekli.");
 const t=square(target,a),s=square(source,b);
 const m=canvas(512,512),mc=m.getContext("2d"),scale=512/t.win.side;
 mc.fillStyle="#000";mc.fillRect(0,0,512,512);mc.fillStyle="#fff";
 const map=points=>points.map(([x,y])=>[(x-t.win.x)*scale,(y-t.win.y)*scale]);
 polygon(mc,map(target.points));mc.clip();
 if(depthGuide?.active()){polygon(mc,map(depthGuide.guide(a)));mc.clip();}
 mc.fillRect(0,0,512,512);
 const res=await fetch(engine.origin+"/api/head-view",{method:"POST",headers:engineHeaders(engine,{"Content-Type":"application/json"}),body:JSON.stringify({images:[t.c.toDataURL("image/png"),s.c.toDataURL("image/png")],mask:m.toDataURL("image/png")}),signal:AbortSignal.timeout(420000)});
 if(!res.ok){const err=await res.json().catch(()=>({}));throw Error(err.error||"Yerel motor HTTP "+res.status);}
 const out=await decode(await res.blob());if(out.width!==512||out.height!==512)throw Error("Motor kırpımı beklenen ölçüde değil.");
 const patch=canvas(a.w,a.h);patch.getContext("2d").drawImage(out,(a.x-t.win.x)*512/t.win.side,(a.y-t.win.y)*512/t.win.side,a.w*512/t.win.side,a.h*512/t.win.side,0,0,a.w,a.h);finish(patch,a);
 }catch(e){status(e.message);}finally{busy=false;controls.forEach(x=>x.disabled=false);$("download").disabled=!resultReady;}};
$("download").onclick=()=>{if(!resultReady)return;$("result").toBlob(blob=>{if(!blob)return;const url=URL.createObjectURL(blob),a=document.createElement("a");a.href=url;a.download="retake-head-view.png";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);},"image/png");};
$("exportBank").onclick=()=>{if(busy)return;try{const blob=createHeadBundle([...bank].map(([id,blob])=>({id,blob}))),url=URL.createObjectURL(blob),a=document.createElement("a");a.href=url;a.download="retake-25-aci.retakehead";a.click();setTimeout(()=>URL.revokeObjectURL(url),5000);status("Özel açı arşivi oluşturuldu. Kişisel fotoğraflar içerir; güvenli sakla.");}catch(e){status(e.message);}};
$("importBank").onchange=async()=>{if(busy||!$("importBank").files[0])return;if(!confirm("Bu cihazdaki ek açı bankası arşivdeki fotoğraflarla değiştirilsin mi? Mevcut yüz profiline dokunulmaz.")){$("importBank").value="";return;}busy=true;try{const records=await readHeadBundle($("importBank").files[0]);for(const r of records){const im=await fileImage(r.blob);if(Math.min(im.width,im.height)<480)throw Error("Arşivde düşük çözünürlüklü fotoğraf var.");r.thumbnail=await thumbnail(im);}await replaceHeadBank(records);await reloadBank();status(records.length+" açı yerel olarak içe aktarıldı.");}catch(e){status(e.message);}finally{busy=false;$("importBank").value="";}};
async function reloadBank(){
  const loaded=await loadHeadBank(), next=[];
  let rejected=0;
  for(const r of loaded.records){
    try{
      const im=await fileImage(r.blob);
      if(Math.min(im.width,im.height)<480)throw Error("Düşük çözünürlük.");
      next.push({...r,thumbnail:r.thumbnail instanceof Blob?r.thumbnail:await thumbnail(im)});
    }catch{rejected++;}
  }
  bank.clear();thumbnails.clear();origins.clear();
  for(const r of next){bank.set(r.id,r.blob);thumbnails.set(r.id,r.thumbnail);origins.set(r.id,r.origin);}
  $("publishedStatus").textContent=loaded.publishedError?"GitHub arşivi okunamadı; mevcut cihaz kayıtları kullanılıyor.":loaded.publishedCount?loaded.publishedCount+" GitHub açısı bulundu. Aynı açıdaki cihaz kaydı önceliklidir.":"GitHub arşivi henüz yayımlanmamış.";
  if(loaded.localError||rejected)status("Bazı açı kayıtları okunamadı ("+rejected+").");
  renderBank();await refreshSource();
}
busy=true;
try{await reloadBank();}catch(e){status("Açı bankası açılamadı: "+e.message);}finally{busy=false;}

depthGuide=mountDepthStudio({onChange:()=>{invalidate();preview(target);},status,isBusy:()=>busy});
