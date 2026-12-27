"""Reproducible Born-distributed targets, classical interpolation and terrain clearance."""
import json
import math
import random
import struct
import zlib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
EXPORT = ROOT / "Blender/Landscape/export"
SEED = 20261123
LENGTH = 66
HZ = 8


def inverse_born(draw, phase):
    low, high = 0., 1.
    for _ in range(42):
        u = (low + high) / 2
        theta = math.pi*u
        cdf = (u-math.sin(2*theta)/(4*math.pi)-math.sin(4*theta)/(8*math.pi)
               +math.cos(phase)*(math.sin(theta)/math.pi-math.sin(3*theta)/(3*math.pi)))
        if cdf < draw:
            low = u
        else:
            high = u
    return (low + high) / 2


def load_ground():
    info = json.loads((EXPORT/"landscape_manifest.json").read_text(encoding="utf-8"))["heightmap"]
    raw = (EXPORT/info["file"]).read_bytes()
    chunks, offset = [], 8
    while offset < len(raw):
        n = struct.unpack_from(">I", raw, offset)[0]
        if raw[offset+4:offset+8] == b"IDAT":
            chunks.append(raw[offset+8:offset+8+n])
        offset += n+12
    size=info["size"]
    rows=np.frombuffer(zlib.decompress(b"".join(chunks)),dtype=np.uint8).reshape((size,2*size+1))
    assert not rows[:,0].any(), "Unexpected heightmap filter"
    heights=rows[:,1:].copy().view(">u2")*((info["maxY"]-info["minY"])/65535)+info["minY"]
    def ground(x,z):
        xx, zz = (np.clip((v-o)*(size-1)/w,0,size-1) for v,o,w in zip((x,z),info["origin"],info["extent"]))
        i,j=int(xx),int(zz)
        u,v=xx-i,zz-j
        i1,j1=min(i+1,size-1),min(j+1,size-1)
        return float((1-v)*((1-u)*heights[j,i]+u*heights[j,i1])+v*((1-u)*heights[j1,i]+u*heights[j1,i1]))
    return ground


def make_sample():
    rng=random.Random(SEED)
    times=np.arange(-11,89,11,dtype=float)
    targets=[]
    for t in times:
        ux=inverse_born(rng.random(),.11*t)
        uz=inverse_born(rng.random(),.11*(84/144)**2*t+math.pi/2)
        targets.append(np.array([84*ux-42,144*uz-72]))
    ground=load_ground()
    stamps=np.arange(0,LENGTH+0.5/HZ,1/HZ)
    coords=[]
    for t in stamps:
        i=min(len(targets)-3,1+int(t/11))
        u=(t-times[i])/11
        a,b,c,d=targets[i-1:i+3]
        # Hermite tangents follow the angle bisector, with short handles at tight turns.
        def tangent(p,q,r):
            l,rgt=q-p,r-q
            lhs,rhs=np.linalg.norm(l),np.linalg.norm(rgt)
            return (l/max(.001,lhs)+rgt/max(.001,rhs))*.5*min(lhs,rhs)
        first,last=tangent(a,b,c),tangent(b,c,d)
        xy=(2*u**3-3*u*u+1)*b+(u**3-2*u*u+u)*first+(-2*u**3+3*u*u)*c+(u**3-u*u)*last
        coords.append(np.clip(xy,[-42,-72],[42,72]))
    # A terrain envelope covers the vessel's full footprint and is softened over time.
    floors=[]
    for x,z in coords:
        upper=max(ground(x+9*math.cos(k*math.pi/4),z+9*math.sin(k*math.pi/4)) for k in range(8))
        floors.append(max(upper,ground(x,z)))
    requested=np.maximum(np.asarray(floors)+12,17+2*np.sin(stamps*.18))
    envelope=np.array([max(requested[max(0,i-6):i+7]) for i in range(len(coords))])
    height=np.convolve(np.pad(envelope,(5,5),mode="edge"),np.ones(11)/11,mode="valid")
    samples=[dict(t=round(float(t),3),position=[round(float(x),4),round(float(y),4),round(float(z),4)],
                  ground=round(ground(x,z),4),footprint_ground=round(float(floor),4))
             for t,(x,z),y,floor in zip(stamps,coords,height,floors)]
    return dict(seed=SEED,axes="Unity X,Y-up,Z; metres",frequency_hz=HZ,domain_x=[-42,42],domain_z=[-72,72],
                model="Independent infinite-square-well Born inverse CDF in X,Z; classic smooth flight between targets",
                targets=[dict(t=int(t),x=round(float(v[0]),5),z=round(float(v[1]),5)) for t,v in zip(times,targets)],
                samples=samples)


if __name__=="__main__":
    data=make_sample()
    (ROOT/"Process/Nautilus/flight_sample.json").write_text(json.dumps(data,indent=1),encoding="utf-8")
    print("Anchors",data["targets"])
