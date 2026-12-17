import { POSE_KEY_POINTS } from "./real-face.js";

const clamp = (value, min, max) => Math.max(min, Math.min(max, value));

export function getSimilarityTransform(sourceLeft, sourceRight, targetLeft, targetRight) {
  const points = [sourceLeft, sourceRight, targetLeft, targetRight];
  if (points.some((point) => !point || !Number.isFinite(point.x) || !Number.isFinite(point.y))) {
    throw new TypeError("Eye alignment points must contain finite x/y coordinates.");
  }

  const sourceDx = sourceRight.x - sourceLeft.x;
  const sourceDy = sourceRight.y - sourceLeft.y;
  const sourceDistance = Math.hypot(sourceDx, sourceDy);
  const targetDx = targetRight.x - targetLeft.x;
  const targetDy = targetRight.y - targetLeft.y;
  const targetDistance = Math.hypot(targetDx, targetDy);

  if (sourceDistance < 1 || targetDistance < 1) {
    throw new RangeError("Eye distance is too small for face alignment.");
  }

  const scale = targetDistance / sourceDistance;
  const angle = Math.atan2(sourceDy, sourceDx);
  const cos = Math.cos(angle);
  const sin = Math.sin(angle);
  const a = scale * cos;
  const b = -scale * sin;
  const c = scale * sin;
  const d = scale * cos;
  const sourceMidX = (sourceLeft.x + sourceRight.x) / 2;
  const sourceMidY = (sourceLeft.y + sourceRight.y) / 2;
  const targetMidX = (targetLeft.x + targetRight.x) / 2;
  const targetMidY = (targetLeft.y + targetRight.y) / 2;

  return {
    a,
    b,
    c,
    d,
    e: targetMidX - a * sourceMidX - c * sourceMidY,
    f: targetMidY - b * sourceMidX - d * sourceMidY,
    scale
  };
}

export function calculateReferenceWeight(metrics) {
  const values = [
    metrics?.faceAreaRatio,
    metrics?.frontalness,
    metrics?.sharpness,
    metrics?.exposure
  ];
  if (values.some((value) => !Number.isFinite(value))) {
    throw new TypeError("Reference quality metrics must be finite numbers.");
  }

  const area = clamp(metrics.faceAreaRatio / 0.08, 0, 1);
  const frontalness = clamp(metrics.frontalness, 0, 1);
  const sharpness = clamp(metrics.sharpness, 0, 1);
  const exposure = clamp(metrics.exposure, 0, 1);
  const score = area * 0.20 + frontalness * 0.35 + sharpness * 0.30 + exposure * 0.15;

  // Every detected face remains in the identity profile. Better views receive
  // two or three votes instead of allowing one blurry/oblique image to dominate.
  return clamp(1 + Math.round(score * 2), 1, 3);
}

export function weightedAverageRGBA(images) {
  if (!Array.isArray(images) || images.length === 0) {
    throw new TypeError("At least one aligned reference image is required.");
  }

  const length = images[0]?.data?.length;
  if (!Number.isInteger(length) || length === 0 || length % 4 !== 0) {
    throw new TypeError("Reference pixel data must be a non-empty RGBA buffer.");
  }

  const normalized = images.map((image) => {
    if (!image?.data || image.data.length !== length ||
        !Number.isFinite(image.weight) || image.weight <= 0) {
      throw new TypeError("Reference buffers must have equal RGBA size and positive weights.");
    }
    return { data: image.data, weight: image.weight };
  });

  const totalWeight = normalized.reduce((sum, image) => sum + image.weight, 0);
  const output = new Uint8ClampedArray(length);
  for (let index = 0; index < length; index += 1) {
    let value = 0;
    for (const image of normalized) {
      value += image.data[index] * image.weight;
    }
    output[index] = Math.round(value / totalWeight);
  }
  return output;
}

// R96: descriptive statistics only. No face selection, identity score, or
// generation decision consumes these values. Expression and perspective can
// alter even a well-measured ratio.
const REGIONAL_PAIRS = Object.freeze({
  faceHeight:[10,152], cheekWidth:[234,454], jawWidth:[58,288],
  noseWidth:[98,327], noseLength:[168,1], mouthWidth:[61,291],
  leftEyeWidth:[33,133], rightEyeWidth:[263,362],
  leftEyeOpening:[159,145], rightEyeOpening:[386,374],
  mouthOpening:[13,14], lipSpan:[0,17],
  leftBrowEye:[105,159], rightBrowEye:[334,386]
});
const roundRegion = n => Number(n.toFixed(4));
const middleRegion = values => {
  const sorted=[...values].sort((a,b)=>a-b);
  const m=Math.floor(sorted.length/2);
  return sorted.length%2 ? sorted[m] : (sorted[m-1]+sorted[m])/2;
};
function regionalEvidence(rows) {
  const index=id=>POSE_KEY_POINTS.indexOf(id)*2;
  const point=(d,id)=>[d[index(id)],d[index(id)+1]];
  // The descriptor is defined in a canonical eye frame. Reject a plausible
  // distance with wrong orientation/translation from the regional evidence.
  const canonical=rows.filter(d=>{
    const l=point(d,33), r=point(d,263);
    return Math.abs(l[0]+.5)<=.02 && Math.abs(r[0]-.5)<=.02 &&
      Math.abs(l[1])<=.02 && Math.abs(r[1])<=.02;
  });
  const metrics=Object.fromEntries(Object.entries(REGIONAL_PAIRS).map(([name,[a,b]])=>{
    const values=canonical.map(d=>{
      const p=point(d,a), q=point(d,b);
      return Math.hypot(p[0]-q[0],p[1]-q[1]);
    }).filter(v=>Number.isFinite(v)&&v>=0&&v<8);
    // Zero opening is valid for closed eyes/mouth, not for structural widths.
    const valid=values.filter(v=>v>0||name.endsWith("Opening"));
    if(valid.length<5)return [name,{count:valid.length,median:null,mad:null}];
    const m=middleRegion(valid);
    const mad=middleRegion(valid.map(v=>Math.abs(v-m)));
    return [name,{count:valid.length,median:roundRegion(m),mad:roundRegion(mad)}];
  }));
  return {canonicalCount:canonical.length,metrics};
}

/** Local, advisory 2D reference coverage. Nose displacement is an eye-frame
 * proxy, not a yaw angle, 3D anatomy, or proof of identity. */
export function summarizeReferenceCoverage(descriptors, weights, total = 25) {
  if (!Number.isInteger(total) || total < 1 || total > 25) throw new TypeError("invalid reference count");
  const groups={front:[],imageLeft:[],imageRight:[]};
  const weightCounts=[0,0,0];
  let unknown=0,unknownWeights=0;
  const point=(d,id)=> {
    const i=POSE_KEY_POINTS.indexOf(id)*2;
    return [d[i],d[i+1]];
  };
  const distance=(d,a,b)=>Math.hypot(...point(d,a).map((v,i)=>v-point(d,b)[i]));
  for(let i=0;i<total;i++){
    const w=weights?.[i];
    if(Number.isInteger(w)&&w>=1&&w<=3)weightCounts[w-1]++;else unknownWeights++;
    const d=descriptors?.[i];
    if(!Array.isArray(d)||d.length!==POSE_KEY_POINTS.length*2||
      !d.every(v=>Number.isFinite(v)&&Math.abs(v)<=8)||
      Math.abs(distance(d,33,263)-1)>0.02){unknown++;continue;}
    const offset=point(d,1)[0];
    const group=Math.abs(offset)<=0.10?"front":offset<0?"imageLeft":"imageRight";
    groups[group].push(d);
  }
  const median=values=>{
    const v=values.filter(n=>Number.isFinite(n)&&n>0&&n<8).sort((a,b)=>a-b);
    if(v.length<3)return null;
    const middle=Math.floor(v.length/2);
    return Number((v.length%2?v[middle]:(v[middle-1]+v[middle])/2).toFixed(3));
  };
  // Apparent geometry only; the three views must never be pooled as anatomy.
  const regions={faceHeight:[10,152],cheekWidth:[234,454],mouthWidth:[61,291],
    noseWidth:[98,327],leftEyeWidth:[33,133],rightEyeWidth:[263,362]};
  const views=Object.fromEntries(Object.entries(groups).map(([key,rows])=>[key,{
    count:rows.length,ratios:Object.fromEntries(Object.entries(regions).map(([name,[a,b]])=>[name,median(rows.map(d=>distance(d,a,b)))])),regional:regionalEvidence(rows)
  }]));
  return {total,unknown,unknownWeights,weightCounts,views,
    missing:Object.keys(views).filter(key=>views[key].count<3)};
}

export function describeReferenceBankCoverage(summary) {
  if(!summary || summary.total-summary.unknown===0)return "Referans açı kapsamı henüz ölçülmedi. Tam yüz profili oluşturulduğunda burada görünecek.";
  const v=summary.views;
  const names={front:"önden",imageLeft:"görüntü soluna dönük",imageRight:"görüntü sağına dönük"};
  const coverage=Object.keys(names).map(k=>names[k]+" "+v[k].count).join(" · ");
  const gaps=summary.missing.map(k=>names[k]).join(", ");
  const ratios=Object.entries(v.front.ratios).filter(([,value])=>value!==null);
  const regionNames={faceHeight:"yüz yüksekliği",cheekWidth:"yanak genişliği",mouthWidth:"ağız genişliği",noseWidth:"burun genişliği",leftEyeWidth:"birinci göz genişliği",rightEyeWidth:"ikinci göz genişliği"};
  return "Yaklaşık 2B açı kapsamı: "+coverage+" · ölçülemedi "+summary.unknown+
    ". Kalite ağırlığı (1/2/3): "+summary.weightCounts.join("/")+" · bilinmiyor "+summary.unknownWeights+
    (gaps?". Az örnekli görünüm (3'ten az): "+gaps+".":" . Üç görünümde de en az 3 örnek var.")+
    (ratios.length?" Önden görünüm medyanları (gözler arası mesafeye oran): "+ratios.map(([k,v])=>regionNames[k]+" "+v.toFixed(3)).join("; ")+".":"")+
    describeRegionalEvidence(v)+
    " Bu yerel görünüm analizi kimlik doğrulaması veya 3B anatomi değildir; seçim değişmez.";
}

function describeRegionalEvidence(views) {
  const labels={front:"ön",imageLeft:"görüntü solu",imageRight:"görüntü sağı"};
  const names={faceHeight:"yüz yüksekliği",cheekWidth:"yanak",jawWidth:"çene",
    noseWidth:"burun genişliği",noseLength:"burun uzunluğu",mouthWidth:"ağız genişliği",
    leftEyeWidth:"1. göz",rightEyeWidth:"2. göz",leftEyeOpening:"1. göz açıklığı",
    rightEyeOpening:"2. göz açıklığı",mouthOpening:"ağız açıklığı",lipSpan:"dudak aralığı",
    leftBrowEye:"1. kaş-göz",rightBrowEye:"2. kaş-göz"};
  const details=Object.entries(labels).map(([key,label])=>{
    const e=views[key]?.regional;
    if(!e||e.canonicalCount<5)return label+": yetersiz örnek";
    const metrics=Object.entries(e.metrics).filter(([,m])=>m.median!==null)
      .map(([name,m])=>names[name]+" "+m.median.toFixed(3)+" ±"+m.mad.toFixed(3)+" (n="+m.count+")");
    return label+": "+(metrics.join(", ")||"ölçülemedi");
  });
  return " Bölgesel 2B dağılım (medyan ± medyan mutlak sapma; en az 5 örnek; güven aralığı değil): "+
    details.join("; ")+". İfade ve perspektif ölçüleri etkiler; sakal, saç, kulak ve gerçek 3B anatomi bu veriden ölçülmez.";
}
