"""Bake six small alpha-tested far cards directly from the exported vegetation geometry."""
import json
import struct
import zlib
from pathlib import Path
import numpy as np


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind+data))


def save_png(path, rgba):
    height,width,_=rgba.shape
    data=b"".join(b"\x00"+row.tobytes() for row in rgba)
    path.write_bytes(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",width,height,8,6,0,0,0))+
                     chunk(b"IDAT",zlib.compress(data,8))+chunk(b"IEND",b""))


def bake(root):
    export=root/"Blender"/"Landscape"/"export"
    with (export/"Landscape.glb").open("rb") as f:
        f.seek(12);length,kind=struct.unpack("<II",f.read(8));model=json.loads(f.read(length))
        length,kind=struct.unpack("<II",f.read(8));binary=f.read(length)
    def values(accessor):
        a=model["accessors"][accessor];v=model["bufferViews"][a["bufferView"]]
        dtype={5121:"u1",5123:"<u2",5125:"<u4",5126:"<f4"}[a["componentType"]]
        dim={"SCALAR":1,"VEC2":2,"VEC3":3,"VEC4":4}[a["type"]]
        offset=a.get("byteOffset",0)+v.get("byteOffset",0)
        item=np.dtype(dtype).itemsize
        return np.ndarray((a["count"],dim),dtype=dtype,buffer=binary,offset=offset,
                          strides=(v.get("byteStride",item*dim),item))
    size=128
    palette=json.loads((export/"MaterialPalette.json").read_text())["materials"]
    colors={v["name"]:np.array([v["color"][c] for c in "rgb"]) for v in palette}
    report={}
    for name in ("CloudPine","MountainPine","SilverShrub","RibbonGrass","CliffFern","RockVine"):
        mesh=next(m for m in model["meshes"] if m["name"]==name+"_000")
        pos=np.concatenate([values(p["attributes"]["POSITION"]) for p in mesh["primitives"]])
        lo=pos.min(axis=0);hi=pos.max(axis=0)
        sx=(hi[0]-lo[0]) or 1.;sz=(hi[2]-lo[2]) or 1.
        width=max(sx,sz);height=hi[1]-lo[1]
        mat=np.zeros((size,size,4),dtype=np.uint8)
        depth=np.full((size,size),-1.e10)
        for primitive in mesh["primitives"]:
            v=values(primitive["attributes"]["POSITION"])
            screen=np.stack(((v[:,0]-(hi[0]+lo[0])*.5)/width+.5,1-(v[:,1]-lo[1])/height),axis=1)*(size-3)+1
            tri=values(primitive["indices"]).reshape(-1,3)
            cname=model["materials"][primitive["material"]]["name"]
            linear=colors.get(cname,np.array([.13,.23,.12]))
            for ids in tri:
                a,b,c=screen[ids];ab=b-a;ac=c-a;area=ab[0]*ac[1]-ab[1]*ac[0]
                if abs(area)<1.e-5:continue
                xmin=max(0,int(np.floor(min(a[0],b[0],c[0]))));xmax=min(size-1,int(np.ceil(max(a[0],b[0],c[0]))))
                ymin=max(0,int(np.floor(min(a[1],b[1],c[1]))));ymax=min(size-1,int(np.ceil(max(a[1],b[1],c[1]))))
                yy,xx=np.mgrid[ymin:ymax+1,xmin:xmax+1]
                xx=xx+.5;yy=yy+.5
                wa=((b[0]-xx)*(c[1]-yy)-(b[1]-yy)*(c[0]-xx))/area
                wb=((c[0]-xx)*(a[1]-yy)-(c[1]-yy)*(a[0]-xx))/area
                wc=1-wa-wb
                z=wa*v[ids[0],2]+wb*v[ids[1],2]+wc*v[ids[2],2]
                region=depth[ymin:ymax+1,xmin:xmax+1];valid=(np.minimum(np.minimum(wa,wb),wc)>=-.0001)&(z>region)
                region[valid]=z[valid]
                normal=np.cross(v[ids[1]]-v[ids[0]],v[ids[2]]-v[ids[0]])
                normal/=max(1.e-6,np.linalg.norm(normal))
                shade=.72+.28*abs(np.dot(normal,[.38,.81,.43]))
                rgba=mat[ymin:ymax+1,xmin:xmax+1]
                rgba[valid,:3]=np.round(255*np.clip(shade*linear,0,1)**(1/2.2)).astype(np.uint8)
                rgba[valid,3]=255
        coverage=np.count_nonzero(mat[:,:,3])/size**2
        assert .015<coverage<.93,(name,coverage)
        save_png(export/"unity_textures"/("LOD_"+name+".png"),mat)
        report[name]=round(coverage,4)
    return report


if __name__=="__main__":
    print(bake(Path(__file__).resolve().parent.parent))

