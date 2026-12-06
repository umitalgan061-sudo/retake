// Geometry only. OBJ/PLY point data is never uploaded or interpreted as identity.
export const MAX_SCAN_BYTES=64*1024*1024;
const MAX_VERTICES=2000000, SAMPLE_LIMIT=60000, MAX_HEADER=65536;
const TYPES={char:[1,"getInt8"],int8:[1,"getInt8"],uchar:[1,"getUint8"],uint8:[1,"getUint8"],short:[2,"getInt16"],int16:[2,"getInt16"],ushort:[2,"getUint16"],uint16:[2,"getUint16"],int:[4,"getInt32"],int32:[4,"getInt32"],uint:[4,"getUint32"],uint32:[4,"getUint32"],float:[4,"getFloat32"],float32:[4,"getFloat32"],double:[8,"getFloat64"],float64:[8,"getFloat64"]};
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
function build(points,count,format) {
  if(points.length<4)throw Error("Tarama en az dört geçerli 3B nokta içermeli.");
  let min=[Infinity,Infinity,Infinity],max=[-Infinity,-Infinity,-Infinity];
  for(const p of points)for(let k=0;k<3;k++){min[k]=Math.min(min[k],p[k]);max[k]=Math.max(max[k],p[k]);}
  const dims=max.map((v,k)=>v-min[k]),scale=Math.max(...dims);
  if(!Number.isFinite(scale)||scale<=0||dims.filter(d=>d>scale*1e-5).length<2)throw Error("Tarama geometrisi geçersiz.");
  const center=min.map((v,k)=>v+dims[k]/2);
  return {format,count,sampled:points.length,dimensions:dims,points:points.map(p=>[(p[0]-center[0])/scale,(p[1]-center[1])/scale,(p[2]-center[2])/scale,p[3]])};
}
function vertex(x,y,z,color) {
  if(![x,y,z].every(v=>Number.isFinite(v)&&Math.abs(v)<1e9))throw Error("Geçersiz 3B koordinat.");
  return [x,y,z,color];
}
function rgb(values,normalized=false){
  if(values.length!==3||!values.every(Number.isFinite))return null;
  return values.map(v=>Math.round(clamp(v*(normalized?255:1),0,255)));
}
export function parseOBJ(text){
  const rows=text.split(/\r?\n/);let count=0;
  for(const line of rows)if(/^\s*v\s+/.test(line))count++;
  if(count<4||count>MAX_VERTICES)throw Error("OBJ nokta sayısı desteklenmiyor.");
  const stride=Math.ceil(count/SAMPLE_LIMIT),points=[];let index=0;
  for(const line of rows){
    if(!/^\s*v\s+/.test(line))continue;
    const tokens=line.trim().split(/\s+/).slice(1);
    if(tokens.length<3)throw Error("OBJ koordinatı eksik.");
    const xyz=tokens.slice(0,3).map(Number);
    const c=tokens.length===6?tokens.slice(3,6).map(Number):[];
    const p=vertex(...xyz,rgb(c,c.length===3&&c.every(v=>v>=0&&v<=1)));
    if(index++%stride===0)points.push(p);
  }
  // Faces, mtllib, image references and all external assets are ignored.
  return build(points,count,"OBJ");
}
export function parsePLY(buffer){
  const bytes=new Uint8Array(buffer),prefix=new TextDecoder().decode(bytes.subarray(0,Math.min(MAX_HEADER,bytes.length)));
  const match=/(?:^|\n)end_header\r?\n/.exec(prefix);
  if(!match)throw Error("PLY başlığı eksik veya çok büyük.");
  const end=match.index+match[0].length;
  // Only ASCII header fields are permitted, so character offsets are byte offsets.
  const header=prefix.slice(0,end);
  if(!/^[\x09\x0a\x0d\x20-\x7e]*$/.test(header)||!/^ply\r?\n/.test(header))throw Error("PLY başlığı geçersiz.");
  let format=null,element=null,count=0,props=[],first=null;
  for(const line of header.split(/\r?\n/)){
    const parts=line.trim().split(/\s+/);
    if(parts[0]==="format"){format=parts[1];if(parts[2]!=="1.0")throw Error("PLY sürümü desteklenmiyor.");}
    if(parts[0]==="element"){element=parts[1];if(first===null)first=element;if(element==="vertex"){count=Number(parts[2]);}}
    if(parts[0]==="property"&&element==="vertex"){
      if(parts.length!==3||!Object.hasOwn(TYPES,parts[1])||props.some(p=>p.name===parts[2]))throw Error("PLY nokta özelliği desteklenmiyor.");
      props.push({type:parts[1],name:parts[2]});
    }
  }
  if(first!=="vertex"||!Number.isInteger(count)||count<4||count>MAX_VERTICES||props.length>32||
    !["ascii","binary_little_endian","binary_big_endian"].includes(format))throw Error("PLY biçimi veya nokta sayısı desteklenmiyor.");
  if(props.some(p=>/^(?:f_dc_|f_rest_|scale_|rot_|opacity$)/.test(p.name)))throw Error("Gaussian splat değil, normal OBJ/PLY geometri dışa aktarımı kullan.");
  const indexes=["x","y","z"].map(k=>props.findIndex(p=>p.name===k));
  if(indexes.some(i=>i<0))throw Error("PLY x/y/z koordinatları eksik.");
  const ci=["red","green","blue"].map(k=>props.findIndex(p=>p.name===k));
  const color=ci.every(i=>i>=0);
  const stride=Math.ceil(count/SAMPLE_LIMIT),points=[];
  const fromValues=values=>vertex(...indexes.map(i=>values[i]),color?rgb(ci.map(i=>values[i])):null);
  if(format==="ascii"){
    const rows=new TextDecoder().decode(bytes.subarray(end)).split(/\r?\n/);
    if(rows.length<count)throw Error("PLY noktaları eksik.");
    for(let i=0;i<count;i++){
      const values=rows[i].trim().split(/\s+/).map(Number);
      if(values.length!==props.length)throw Error("PLY nokta satırı geçersiz.");
      const p=fromValues(values);if(i%stride===0)points.push(p);
    }
  }else{
    const rowBytes=props.reduce((n,p)=>n+TYPES[p.type][0],0);
    if(end+rowBytes*count>bytes.length)throw Error("PLY nokta verisi eksik.");
    const view=new DataView(buffer),little=format==="binary_little_endian";
    for(let i=0;i<count;i++){
      let offset=end+i*rowBytes;
      const values=props.map(p=>{const [size,method]=TYPES[p.type];const v=view[method](offset,little);offset+=size;return v;});
      const p=fromValues(values);if(i%stride===0)points.push(p);
    }
  }
  return build(points,count,"PLY");
}
export async function readScan(file,name=file?.name){
  if(!(file instanceof Blob)||file.size<1||file.size>MAX_SCAN_BYTES)throw Error("Tarama dosyası en fazla 64 MB olabilir.");
  if(/\.obj$/i.test(name||""))return parseOBJ(await file.text());
  if(/\.ply$/i.test(name||""))return parsePLY(await file.arrayBuffer());
  throw Error("OBJ veya PLY geometri dosyası seç.");
}
export function projectScan(scan,{yaw=0,pitch=0,roll=0,flipY=false}={}){
  if(![yaw,pitch,roll].every(v=>Number.isFinite(v)&&Math.abs(v)<=360))throw Error("Geçersiz açı.");
  const rad=v=>v*Math.PI/180,cy=Math.cos(rad(yaw)),sy=Math.sin(rad(yaw)),cp=Math.cos(rad(pitch)),sp=Math.sin(rad(pitch)),cr=Math.cos(rad(roll)),sr=Math.sin(rad(roll));
  return scan.points.map(([x,y,z,color])=>{
    if(flipY)y=-y;
    const a=cy*x+sy*z,b=-sy*x+cy*z,c=cp*y-sp*b,d=sp*y+cp*b;
    return [cr*a-sr*c,-(sr*a+cr*c),d,color];
  });
}
export function scanHull(points){
  const sorted=points.map(p=>[p[0],p[1]]).sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
  const cross=(o,a,b)=>(a[0]-o[0])*(b[1]-o[1])-(a[1]-o[1])*(b[0]-o[0]);
  const half=rows=>{const out=[];for(const p of rows){while(out.length>=2&&cross(out.at(-2),out.at(-1),p)<=0)out.pop();out.push(p);}return out;};
  const lo=half(sorted),hi=half(sorted.reverse()),hull=[...lo.slice(0,-1),...hi.slice(0,-1)];
  if(hull.length<3)throw Error("Bu açıdan geçerli siluet üretilemedi.");
  return hull;
}
export function fitScanHull(hull,bounds){
  const xs=hull.map(p=>p[0]),ys=hull.map(p=>p[1]),left=Math.min(...xs),top=Math.min(...ys),w=Math.max(...xs)-left,h=Math.max(...ys)-top;
  if(!(w>0&&h>0&&bounds.w>0&&bounds.h>0))throw Error("Geçersiz siluet.");
  const s=Math.min(bounds.w/w,bounds.h/h),x=bounds.x+(bounds.w-w*s)/2,y=bounds.y+(bounds.h-h*s)/2;
  return hull.map(p=>[x+(p[0]-left)*s,y+(p[1]-top)*s]);
}
// Render a measured, vertex-colored point cloud into a transparent view.
 // Z-buffer retains the closest measured surface. Unknown pixels remain transparent.
export function rasterScanColors(points,width,height) {
  if(!Number.isInteger(width)||!Number.isInteger(height)||width<12||height<12||width>384||height>384)throw Error("Tarama çizim ölçüsü geçersiz.");
  if(points.length<128||points.filter(p=>Array.isArray(p[3])&&p[3].length===3).length<points.length*.9)throw Error("Renkli tarama için yeterli gerçek RGB noktası yok.");
  const hull=scanHull(points),box={x:1,y:1,w:width-2,h:height-2},fit=fitScanHull(hull,box);
  const x0=Math.min(...hull.map(p=>p[0])),y0=Math.min(...hull.map(p=>p[1])),x1=Math.max(...hull.map(p=>p[0])),y1=Math.max(...hull.map(p=>p[1]));
  const scale=Math.min(box.w/(x1-x0),box.h/(y1-y0)),ox=box.x+(box.w-(x1-x0)*scale)/2,oy=box.y+(box.h-(y1-y0)*scale)/2;
  const rgba=new Uint8ClampedArray(width*height*4),z=new Float32Array(width*height);z.fill(-Infinity);
  const radius=Math.max(1,Math.min(3,Math.ceil(Math.sqrt((x1-x0)*(y1-y0)*scale*scale/points.length))));
  // Scanline intersections: linear in hull length plus pixels, even for
  // an unusually dense convex hull. Pixel centers determine membership.
  const left=new Float32Array(height),right=new Float32Array(height);
  left.fill(Infinity);right.fill(-Infinity);
  for(let i=0;i<fit.length;i++){
    const a=fit[i],b=fit[(i+1)%fit.length];
    if(a[1]===b[1])continue;
    const from=Math.max(0,Math.ceil(Math.min(a[1],b[1])-.5)),to=Math.min(height,Math.ceil(Math.max(a[1],b[1])-.5));
    for(let y=from;y<to;y++){
      const x=a[0]+(b[0]-a[0])*(y+.5-a[1])/(b[1]-a[1]);
      left[y]=Math.min(left[y],x);right[y]=Math.max(right[y],x);
    }
  }
  const mask=new Uint8Array(width*height);let expected=0;
  for(let y=0;y<height;y++){
    if(!Number.isFinite(left[y])||!Number.isFinite(right[y]))continue;
    const from=Math.max(0,Math.ceil(left[y]-.5)),to=Math.min(width,Math.floor(right[y]-.5)+1);
    if(to>from){mask.fill(1,y*width+from,y*width+to);expected+=to-from;}
  }
  for(const [a,b,depth,color] of points){
    if(!Array.isArray(color))continue;
    const px=Math.floor(ox+(a-x0)*scale),py=Math.floor(oy+(b-y0)*scale);
    for(let dy=-radius;dy<=radius;dy++)for(let dx=-radius;dx<=radius;dx++){
      if(dx*dx+dy*dy>radius*radius)continue;
      const x=px+dx,y=py+dy;if(x<0||y<0||x>=width||y>=height)continue;
      const i=y*width+x;if(!mask[i]||depth<=z[i])continue;
      z[i]=depth;rgba.set([color[0],color[1],color[2],255],i*4);
    }
  }
  let covered=0;for(let i=3;i<rgba.length;i+=4)if(rgba[i])covered++;
  const coverage=covered/Math.max(1,expected);
  if(coverage<.65)throw Error("Bu açıdaki renkli tarama çok eksik (%"+Math.round(coverage*100)+"). Daha iyi tarama veya fotoğraf kullan.");
  return {rgba,width,height,coverage};
}
export function scanAllowed(kind,yaw,pitch){
  // A frontal face scan is not evidence for the rear or full side of a head.
  return kind==="head" || (kind==="face"&&Math.abs(yaw)<=45&&Math.abs(pitch)<=30);
}
function openScanDB(){
  return new Promise((resolve,reject)=>{
    const req=indexedDB.open("retake-private-depth-scans",1);
    req.onupgradeneeded=()=>req.result.createObjectStore("scans",{keyPath:"kind"});
    req.onsuccess=()=>resolve(req.result);req.onerror=()=>reject(req.error);req.onblocked=()=>reject(Error("Tarama bankası başka sekmede açık."));
  });
}
async function scanTransaction(mode,action){
  const db=await openScanDB();
  try{return await new Promise((resolve,reject)=>{const tx=db.transaction("scans",mode),req=action(tx.objectStore("scans"));tx.oncomplete=()=>resolve(req.result);tx.onerror=tx.onabort=()=>reject(tx.error||Error("Tarama kaydı başarısız."));});}finally{db.close();}
}
export const readSavedScan=kind=>scanTransaction("readonly",s=>s.get(kind));
export function saveScan(kind,file){
  if(!["face","head"].includes(kind)||!(file instanceof Blob)||file.size>MAX_SCAN_BYTES||!file.name)throw Error("Geçersiz tarama.");
  return scanTransaction("readwrite",s=>s.put({kind,name:file.name,file}));
}
export const deleteScan=kind=>scanTransaction("readwrite",s=>s.delete(kind));
