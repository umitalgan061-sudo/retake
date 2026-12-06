#!/usr/bin/env python3
"""Generate supplemental head references from the original 360-degree video."""
import argparse, hashlib, json, subprocess, tempfile
from pathlib import Path
import cv2
import numpy as np
ANCHORS=[('front-1',.5),('right-15',1.1),('right-30',1.9),('right-45',2.7),('right-60',3.3),('right-75',4),('right-90',4.8),('rear-right-120',6.6),('rear-right-150',7.7),('rear-1',9.4),('rear-2',10.7),('rear-left-150',12.2),('rear-left-120',14),('left-90',15.5),('left-75',16.6),('left-60',16.9),('left-45',17.6),('left-30',18.9),('left-15',19.6),('front-2',20.9),('front-3',21.7)]
def run(video,output,count=96):
    if not 1<=count<=128: raise ValueError('count must be 1..128')
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    if any(output.iterdir()): raise ValueError('output must be empty')
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        subprocess.run(['ffmpeg','-v','error','-i',str(video),'-vf','fps=12,scale=256:-2','-q:v','4',str(tmp/'p-%04d.jpg')],check=True)
        previews=sorted(tmp.glob('p-*.jpg')); candidates=[]
        for i,p in enumerate(previews):
            t=(i+.5)/12
            if min(abs(t-a) for _,a in ANCHORS)<.09: continue
            gray=cv2.imread(str(p),0)
            if gray is None: continue
            h,w=gray.shape;roi=gray[int(h*.1):int(h*.85),int(w*.15):int(w*.85)]
            score=float(cv2.Laplacian(roi,cv2.CV_64F).var()*(1-np.mean((roi<8)|(roi>247))))
            thumb=cv2.resize(roi,(24,24),interpolation=cv2.INTER_AREA).astype(np.float32)
            candidates.append((i,t,score,thumb))
        selected=[]
        for k in range(count):
            bucket=[x for x in candidates if k*len(previews)/count<=x[0]<(k+1)*len(previews)/count]
            for x in sorted(bucket,key=lambda q:q[2],reverse=True):
                if all(float(np.mean(np.abs(x[3]-y[3])))>=1.5 for y in selected[-8:]): selected.append(x);break
        if not selected: raise ValueError('no usable frames')
        filt='fps=12,select='+ '+'.join(f'eq(n\\,{x[0]})' for x in selected)
        subprocess.run(['ffmpeg','-v','error','-i',str(video),'-vf',filt,'-fps_mode','vfr','-q:v','2',str(tmp/'full-%04d.jpeg')],check=True)
        full=sorted(tmp.glob('full-*.jpeg'))
        if len(full)!=len(selected): raise ValueError('extraction count mismatch')
        entries=[]
        for path,(i,t,score,_) in zip(full,selected):
            slot=min(ANCHORS,key=lambda a:abs(t-a[1]))[0]
            name=f'frame-{i+1:04d}.jpeg';data=path.read_bytes();im=cv2.imread(str(path))
            if im is None or len(data)>2*1024*1024: raise ValueError('invalid JPEG')
            h,w=im.shape[:2];(output/name).write_bytes(data)
            entries.append(dict(file=name,slot=slot,size=len(data),sha256=hashlib.sha256(data).hexdigest(),timeApproxSeconds=round(t,4),sharpness=round(score,3),width=w,height=h))
        (output/'manifest.json').write_text(json.dumps(dict(version=1,source='IMG_5487.mov',angleLabels='nearest temporal anchor; not calibrated',entries=entries),indent=2)+'\n',encoding='utf-8')
        print(f'{len(entries)} supplemental frames, {sum(x["size"] for x in entries)} bytes')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('video');p.add_argument('output');p.add_argument('--count',type=int,default=96);a=p.parse_args();run(a.video,a.output,a.count)
