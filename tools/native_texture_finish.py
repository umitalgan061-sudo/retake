"""Bounded native-resolution skin/beard texture proposal, no invented detail.

Only adjust measured luminance residuals already present in the edited face.
Never copy source identity texture or create synthetic hair/pores.
"""
from __future__ import annotations
import cv2
import numpy as np
import math

REGIONS = {
    "skin": ((.16,.34,.34,.58),(.66,.34,.84,.58),(.30,.13,.70,.31)),
    "lower": ((.32,.51,.68,.60),(.30,.77,.70,.90),(.18,.66,.33,.85),(.67,.66,.82,.85)),
}

def native_texture_candidate(original, composite, bounds, region, strength=1.0):
    if not isinstance(strength,(float,int)) or not math.isfinite(strength) or not 0 < strength <= 1:
        return None
    if region not in REGIONS or original is None or composite is None or original.ndim!=3 or original.shape[2]!=3 or composite.shape!=(*original.shape[:2],4):
        return None
    try:
        x,y,w,h=(float(bounds[k]) for k in ("x","y","width","height"))
    except (ValueError,TypeError,KeyError):
        return None
    if not all(math.isfinite(v) for v in (x,y,w,h)) or min(w,h)<48 or x<0 or y<0 or x+w>original.shape[1] or y+h>original.shape[0]:
        return None
    x0,y0,x1,y1=int(x),int(y),int(math.ceil(x+w)),int(math.ceil(y+h))
    source=original[y0:y1,x0:x1]
    base=composite[y0:y1,x0:x1]
    # Compare like with like: Lab L is not BGR grayscale. Hidden RGB must
    # never influence the residual at a visible matte boundary.
    source_l=cv2.cvtColor(source,cv2.COLOR_BGR2LAB)[:,:,0].astype(np.float32)
    visible=np.where(base[:,:,3:4]>0,base[:,:,:3],source)
    lab=cv2.cvtColor(visible,cv2.COLOR_BGR2LAB)
    luma=lab[:,:,0].astype(np.float32)
    source_res=source_l-cv2.GaussianBlur(source_l,(0,0),1.0)
    residual=luma-cv2.GaussianBlur(luma,(0,0),1.0)
    yy,xx=np.mgrid[y0:y1,x0:x1]
    xx=(xx-x)/w; yy=(yy-y)/h
    weight=np.zeros(luma.shape,np.float32)
    for left,top,right,bottom in REGIONS[region]:
        dist=((xx-(left+right)/2)/((right-left)/2))**2+((yy-(top+bottom)/2)/((bottom-top)/2))**2
        weight=np.maximum(weight,np.clip(1-dist,0,1).astype(np.float32))
    # Do not touch eyelids, lips, high-contrast edges or the matte boundary.
    core=cv2.erode((base[:,:,3]>0).astype(np.uint8),np.ones((5,5),np.uint8))>0
    valid=core&(weight>.25)&(np.abs(residual)<(14 if region=="lower" else 9))&(luma>20)&(luma<235)
    if np.count_nonzero(valid)<40:
        return None
    source_energy=float(np.sqrt(np.mean(source_res[valid]**2)))
    edited_energy=float(np.sqrt(np.mean(residual[valid]**2)))
    if min(source_energy,edited_energy)<.6:
        return None
    gain=float(np.clip(source_energy/edited_energy-1, -.22, .28))*strength
    if abs(gain)<.08:
        return None
    delta=np.clip(residual*gain*weight,-3,3)
    adjusted=np.clip(np.rint(luma+np.where(valid,delta,0)),0,255).astype(np.uint8)
    changed=valid&(adjusted!=lab[:,:,0])
    if np.count_nonzero(changed)<12:
        return None
    lab[:,:,0]=adjusted
    enhanced=cv2.cvtColor(lab,cv2.COLOR_LAB2BGR)
    output=composite.copy()
    output[y0:y1,x0:x1,:3][changed]=enhanced[changed]
    return output
