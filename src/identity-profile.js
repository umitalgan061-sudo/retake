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
    count:rows.length,ratios:Object.fromEntries(Object.entries(regions).map(([name,[a,b]])=>[name,median(rows.map(d=>distance(d,a,b)))]))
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
    " Bu yerel görünüm analizi kimlik doğrulaması veya 3B anatomi değildir; seçim değişmez.";
}
