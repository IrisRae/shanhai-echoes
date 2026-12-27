"""Construct Yunji Gorge. All design coordinates are in Blender: east X, north Y, up Z."""
import json
import csv
import importlib.util
import math
import random
import struct
import sys
import zlib
from pathlib import Path
import bpy
from mathutils import Matrix, Vector
from mathutils.noise import noise_vector, noise

sys.path.insert(0, str(Path(__file__).resolve().parent))
from karst_footings import outer_ground, seat_footing

ROOT = Path(__file__).resolve().parent.parent
ART = ROOT / "Unity" / "Assets" / "Art"
BLEND = ROOT / "Blender" / "Landscape"
EXPORT = BLEND / "export"
R = random.Random(828)
TAU = math.tau
sin, cos, exp = math.sin, math.cos, math.exp
MATERIALS = {}
PALETTE = []
TEXTURES = {}
COUNTS = {}
PBR = EXPORT / "unity_textures"


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n",encoding="utf-8")


def write_heightmap(lo, hi):
    from numpy import array
    size=1025
    coarse=[altitude(-112+x*224/128,-112+y*224/128) for y in range(129) for x in range(129)]
    def interpolate(i,j):
        y,jx=divmod(i,8);x,ix=divmod(j,8)
        if x==128:x,ix=127,8
        if y==128:y,jx=127,8
        k=y*129+x
        a=coarse[k]*(8-ix)+coarse[k+1]*ix
        b=coarse[k+129]*(8-ix)+coarse[k+130]*ix
        return (a*(8-jx)+b*jx)/64
    def chunk(kind,data):
        return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data))
    scanlines=[]
    for y in range(size):
        vals=[round(65535*max(0,min(1,(interpolate(y,x)-lo)/(hi-lo)))) for x in range(size)]
        scanlines.append(b"\0"+array(vals,dtype=">u2").tobytes())
    header=struct.pack(">IIBBBBB",size,size,16,0,0,0,0)
    (EXPORT/"heightmap_1025.png").write_bytes(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",header)+
        chunk(b"IDAT",zlib.compress(b"".join(scanlines),6))+chunk(b"IEND",b""))


def smooth(a, b, x):
    t = min(1, max(0, (x-a)/(b-a)))
    return t*t*(3-2*t)


def hill(x,y,cx,cy,sx,sy,h):
    return h*exp(-((x-cx)/sx)**2-((y-cy)/sy)**2)


def riverx(y):
    return 5*sin(.041*y+.33)+8*sin(.015*y-.65)


def riverwidth(y):
    return 5.7 + 2.0*sin(.074*y+.55) + 4.6*exp(-((y-29)/25)**2)


def altitude(x,y):
    dist=abs(x-riverx(y))
    shore=dist-riverwidth(y)
    s=smooth(-1.7,4.7,shore)
    n=noise((x*.046,y*.046,.37))
    ridges=(hill(x,y,-54,9,23,34,40)+hill(x,y,61,54,19,27,48)+
            hill(x,y,47,-56,29,32,32)+hill(x,y,-65,82,26,24,40)+
            hill(x,y,-81,-60,31,33,42)+hill(x,y,71,-5,27,28,26))
    foothill=smooth(2,27,shore)
    undulation=(1.2+.24*sin(y*.16+x*.09)+.9*n+2.0*noise((x*.028,y*.028,9)))*foothill
    return -1.65 + s*(2.0+undulation) + ridges*foothill*(.91+.12*n)


def water_z(y):
    return .03 + .05*sin(y*.082)


def mkmat(name,color,metal=0,rough=.8,emission=0,tex=None,strength=.23):
    m=bpy.data.materials.new(name)
    m.use_nodes=True
    m.diffuse_color=(*color,1)
    p=m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value=(*color,1)
    p.inputs["Metallic"].default_value=metal
    p.inputs["Roughness"].default_value=rough
    p.inputs["Emission Color"].default_value=(*color,1)
    p.inputs["Emission Strength"].default_value=emission
    entry=dict(name=name,color=dict(zip("rgba",(*color,1))),metallic=metal,roughness=rough,emission=emission)
    if tex:
        nt=m.node_tree
        def add_image(suffix):
            path=PBR/f"{tex}_{suffix}.png"
            image=bpy.data.images.load(str(path),check_existing=True)
            image.colorspace_settings.name="sRGB" if suffix=="BaseColor" else "Non-Color"
            n=nt.nodes.new("ShaderNodeTexImage"); n.image=image
            return n
        c=add_image("BaseColor")
        mix=nt.nodes.new("ShaderNodeMixRGB"); mix.blend_type="MULTIPLY"
        mix.inputs[0].default_value=strength
        mix.inputs[1].default_value=(*color,1)
        nt.links.new(c.outputs["Color"],mix.inputs[2]); nt.links.new(mix.outputs[0],p.inputs["Base Color"])
        nm=nt.nodes.new("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value=.17
        nt.links.new(add_image("Normal").outputs["Color"],nm.inputs["Color"])
        nt.links.new(nm.outputs[0],p.inputs["Normal"])
        nt.links.new(add_image("Roughness").outputs["Color"],p.inputs["Roughness"])
        prefix="Assets/Art/Textures/Landscape/"+tex
        entry.update(albedo=prefix+"_BaseColor.png",normal=prefix+"_Normal.png",
                     roughnessMap=prefix+"_Roughness.png")
        if tex=="Leaf":
            nt.links.new(c.outputs["Alpha"],p.inputs["Alpha"])
            entry.update(shader="Shanhai/FoliageCutout",cutoff=.38)
    PALETTE.append(entry); MATERIALS[name]=m
    return m


class Geometry:
    def __init__(self):
        self.v=[]; self.f=[]; self.m=[]; self.s=[]; self.uv=[]
    def vertex(self,p,uv=None):
        self.v.append(tuple(p)); self.uv.append(uv if uv is not None else (p[0]*.19+p[1]*.035,p[1]*.19+p[2]*.22))
        return len(self.v)-1
    def face(self,indices,mat,smooth=False):
        self.f.append(tuple(indices)); self.m.append(mat); self.s.append(smooth)
    def rings(self,rings,mat,smoothing=False,caps=True,subm=None):
        ids=[[self.vertex(p) for p in ring] for ring in rings]; sides=len(ids[0])
        for k,(a,b) in enumerate(zip(ids,ids[1:])):
            for j in range(sides):
                nxt=(j+1)%sides
                m=subm(k,j) if subm else mat
                self.face((a[j],a[nxt],b[nxt],b[j]),m,smoothing)
        if caps:
            self.face(ids[0][::-1],mat); self.face(ids[-1],mat)
    def bough(self,start,end,r0,r1,mat,sides=6):
        a,b=Vector(start),Vector(end)
        d=(b-a).normalized()
        n=d.cross(Vector((0,0,1)))
        if n.length<.01: n=d.cross(Vector((1,0,0)))
        n.normalize(); u=d.cross(n)
        self.rings([[p+r*(cos(j*TAU/sides)*n+sin(j*TAU/sides)*u) for j in range(sides)] for p,r in ((a,r0),(b,r1))],mat)
    def box(self,center,dimensions,angle,mat):
        x,y,z=center; dx,dy,dz=[k*.5 for k in dimensions]
        c,s=cos(angle),sin(angle)
        self.rings([[(x+c*xx-s*yy,y+s*xx+c*yy,z+zz) for xx,yy in ((-dx,-dy),(dx,-dy),(dx,dy),(-dx,dy))]
                    for zz in (-dz,dz)],mat)
    def blob(self,p,r,sides,mat,seed=0,smooth=False,subm=None):
        x,y,z=p; sx,sy,sz=r
        angles=[j*TAU/sides for j in range(sides)]
        rings=[]
        for row,(h,f) in enumerate(((-.74,.35),(-.32,.90),(.11,1),(.51,.72),(.83,.26))):
            band=[]
            for j,a in enumerate(angles):
                q=1+.105*sin(j*2.15+seed+row*.69)+.08*sin(j*3.35-seed*.41)
                band.append((x+sx*f*q*cos(a),y+sy*f*q*sin(a),z+sz*(h+.06*sin(j*1.81+row+seed))))
            rings.append(band)
        self.rings(rings,mat,smooth,subm=subm)
    def object(self,name,col):
        return mesh_object(name,self,col)


def mesh_object(name,g,col):
    me=bpy.data.meshes.new(name)
    me.from_pydata(g.v,[],g.f); me.update()
    mats=list(dict.fromkeys(g.m))
    for m in mats: me.materials.append(MATERIALS[m])
    nums={m:i for i,m in enumerate(mats)}
    me.polygons.foreach_set("material_index",[nums[k] for k in g.m])
    me.polygons.foreach_set("use_smooth",g.s)
    uv=me.uv_layers.new(name="UVMap")
    uv.data.foreach_set("uv",[v for face in g.f for index in face for v in g.uv[index]])
    obj=bpy.data.objects.new(name,me); col.objects.link(obj)
    return obj


def collection(name):
    result=bpy.data.collections.new(name); bpy.context.scene.collection.children.link(result)
    return result


def terrain(col):
    g=Geometry(); N=128; size=224
    for j in range(N+1):
        y=-size/2+j*size/N
        for i in range(N+1):
            x=-size/2+i*size/N; z=altitude(x,y)
            g.vertex((x,y,z))
    for j in range(N):
        for i in range(N):
            a=j*(N+1)+i
            g.face((a,a+1,a+N+2,a+N+1),"MossBank",True)
    land=g.object("Terrain_Yunji_224m",col)
    # Store normalized grass/mud/rock weights in vertex color RGB and blend the ground
    # textures in Blender. Original 3-region material slots are kept for Unity's fallback.
    me=land.data; weights=me.color_attributes.new(name="GroundWeights",type="FLOAT_COLOR",domain="POINT")
    colors=[]
    for x,y,z in g.v:
        slope=math.hypot(altitude(x+1,y)-altitude(x-1,y),altitude(x,y+1)-altitude(x,y-1))*.5
        rock=smooth(.46,1.17,slope+.20*noise((x*.08,y*.08,2)))
        mud=(1-rock)*max(1-smooth(-.7,4,abs(x-riverx(y))-riverwidth(y)),.23+.18*noise((x*.074,y*.074,4)))
        colors.extend((1-rock-mud,mud,rock,1))
    weights.data.foreach_set("color",colors)
    moss_entry=next(e for e in PALETTE if e["name"]=="MossBank")
    mast="Assets/Art/Textures/Landscape/"
    moss_entry.update(shader="Shanhai/TerrainSplat",extra=[
        dict(slot="_Splat1",texture=mast+"Soil_BaseColor.png"),
        dict(slot="_Splat2",texture=mast+"Rock_BaseColor.png"),
    ])
    for mat_name in ("MossBank",):
        nt=MATERIALS[mat_name].node_tree
        color=nt.nodes.new("ShaderNodeVertexColor");color.layer_name="GroundWeights"
        sep=nt.nodes.new("ShaderNodeSeparateColor");nt.links.new(color.outputs["Color"],sep.inputs["Color"])
        total=None
        for channel,texture,factor in zip(("Red","Green","Blue"),("Moss","Soil","Rock"),((.65,.78,.64),(.66,.58,.48),(.60,.66,.70))):
            image=nt.nodes.new("ShaderNodeTexImage");image.image=bpy.data.images.get(texture+"_BaseColor.png")
            rgb=nt.nodes.new("ShaderNodeMixRGB");rgb.blend_type="MULTIPLY";rgb.inputs[0].default_value=.64
            rgb.inputs[1].default_value=(*factor,1)
            if image.image: nt.links.new(image.outputs["Color"],rgb.inputs[2])
            weighted=nt.nodes.new("ShaderNodeVectorMath");weighted.operation='SCALE'
            nt.links.new(rgb.outputs[0],weighted.inputs[0]);nt.links.new(sep.outputs[channel],weighted.inputs["Scale"])
            if total:
                add=nt.nodes.new("ShaderNodeVectorMath");add.operation="ADD";nt.links.new(total,add.inputs[0]);nt.links.new(weighted.outputs["Vector"],add.inputs[1]);total=add.outputs["Vector"]
            else: total=weighted.outputs["Vector"]
        nt.links.new(total,nt.nodes.get("Principled BSDF").inputs["Base Color"])
    # Water follows the actual valley centerline and intersects the banks.
    water=Geometry()
    for j in range(177):
        y=-112+j*224/176; cx=riverx(y); w=riverwidth(y)+1.55
        for t in (-1,-.6,-.23,.23,.6,1):
            water.vertex((cx+w*t,y,water_z(y)+.025*sin(y*.81+t*2)))
    for j in range(176):
        for i in range(5):
            a=6*j+i;water.face((a,a+1,a+7,a+6),"GlacialWater",True)
    water.object("Water_JadeRiver",col)
    gleam=Geometry()
    for i in range(430):
        y=R.uniform(-110,110);x=riverx(y)+R.uniform(-.75,.75)*riverwidth(y)
        w=R.uniform(.13,1.35);d=R.uniform(.011,.046);z=water_z(y)+.052
        idx=[gleam.vertex((x+xx,y+yy,z)) for xx,yy in ((-w,-d),(.03*w,d),(w,.01),(-.05*w,-d*1.2))]
        gleam.face(idx,"RiverGlint")
    gleam.object("Water_SurfaceGlints",col)


def make_peaks(col):
    g=Geometry()
    locations=[]
    for side in (-1,1):
        for i in range(18):
            x=side*R.uniform(37,108);y=R.uniform(-110,113)
            # Keep windows along the exhibition corridor.
            radius=R.uniform(5.8,15); h=R.uniform(12,40);locations.append((x,y,radius,h,False))
    for j in range(40):
        a=TAU*j/40
        x=(141+R.uniform(-15,23))*cos(a);y=(150+R.uniform(-19,16))*sin(a)
        locations.append((x,y,R.uniform(13,29),R.uniform(27,66),True))
    for i,(x,y,r,h,distant) in enumerate(locations):
        sides=13 if not distant else 11
        tilt=R.uniform(-.17,.17);squash=R.uniform(.72,1.06)
        z=(altitude(x,y)-r*.25) if not distant else -5
        ridges=[R.uniform(.8,1.18) for _ in range(sides)]
        # Eroded vertical faces, scalloped ledges and stepped karst crown.
        rings=[]
        for j,(hh,rr) in enumerate(((0,1.26),(.14,1.0),(.31,.86),(.51,.74),(.62,.67),(.66,.72),(.76,.62),(.89,.51),(.96,.45),(1,.27))):
            ring=[]
            for k in range(sides):
                a=TAU*k/sides
                off=.05*sin(j*.61+k*1.8+i)
                mag=r*rr*(ridges[k]+off)
                ring.append((x+mag*cos(a)+tilt*h*hh,y+mag*squash*sin(a)+.05*h*hh,
                             z+h*(hh+.014*sin(k*2.8+i)+.022*cos(a+.76*i)*hh)))
            rings.append(ring)
        seat_footing(rings, lambda px, py: altitude(px, py) if max(abs(px), abs(py)) < 112
                     else outer_ground(px, py))
        def paint(row,k):
            if row>=8: return "DistantLichen" if distant else "LichenMantle"
            if distant: return "DistantSlate" if (k+i)%8 else "DistantRidge"
            if row in (4,6) and (i+k)%3: return "LichenMantle" if row==6 and k%2 else "WeatheredLedge"
            return "CliffSilver" if (k+i)%6 in (0,1) else "CliffBasalt"
        g.rings(rings,"DistantLichen" if distant else "LichenMantle",False,subm=paint)
    g.object("Karst_WeatheredColumns",col)
    rock=Geometry()
    for i in range(155):
        y=R.uniform(-106,106);side=R.choice((-1,1));x=riverx(y)+side*(riverwidth(y)+R.uniform(-1,28))
        if abs(x-boardx(y))<2.6:continue
        rad=R.uniform(.45,2.35); variant=i%12
        rock.blob((x,y,altitude(x,y)+.30*rad),(rad*(1.04+.20*cos(variant)),rad*(.71+.15*sin(variant)),rad*(.82+.28*cos(variant*3))),
                  7+variant%4,"WeatheredLedge",variant,False,
                  subm=lambda row,sector:"LichenMantle" if row>=3 and sector%4 else "WeatheredLedge" if sector%4 else "CliffSilver")
    rock.object("Rocks_12Forms",col)
    COUNTS["karst_columns"]=len(locations);COUNTS["rock_variants"]=12


def boardx(y):
    return riverx(y)+riverwidth(y)+4.1 + 2.3*sin(y*.037+.7)


def boardz(y):
    x=boardx(y)
    return max(1.75,altitude(x,y)+.75)


def walk(col):
    g=Geometry()
    for i in range(281):
        y=-84+i*.50;x=boardx(y);z=boardz(y)
        derivative=(boardx(y+.5)-boardx(y-.5))
        angle=-math.atan(derivative)
        for k in (-1,1):
            node=Vector((x+k*1.9*cos(angle),y+k*1.9*sin(angle),z))
            if i%8==0:
                g.bough(node-Vector((0,0,2.1)),node+Vector((0,0,1.03)),.12,.105,"BurnishedBronze",6)
                endy=y+4
                if i<278:
                    endang=-math.atan(boardx(endy+.5)-boardx(endy-.5))
                    end=Vector((boardx(endy)+k*1.9*cos(endang),endy+k*1.9*sin(endang),boardz(endy)))
                    for level,r in ((.98,.062),(.49,.027)):
                        g.bough(node+Vector((0,0,level)),end+Vector((0,0,level)),r,r,"BurnishedBronze" if level>.5 else "Cable",6)
                if i%32==0:
                    g.bough(node+Vector((0,0,1.03)),node+Vector((0,0,1.19)),.082,.079,"BeaconLight",8)
        g.box((x,y,z-.095),(3.88,.46*math.sqrt(1+derivative**2),.19),angle,"CoolTimber" if i%7 else "WetTimber")
    g.object("Walkway_PineAndBrass_no_collider",col)
    # A single unbroken collider surface bridges the shadow gaps between boards.
    deck=Geometry()
    for i in range(281):
        y=-84+i*.50; x=boardx(y); z=boardz(y)-.015
        derivative=boardx(y+.5)-boardx(y-.5)
        a=-math.atan(derivative)
        for side in (-1,1):
            deck.vertex((x+side*1.93*cos(a),y+side*1.93*sin(a),z))
    for i in range(280):
        deck.face((2*i,2*i+1,2*i+3,2*i+2),"WetTimber")
    deck.object("Boardwalk_ContinuousDeck",col)
    gx,gy=boardx(40)-.42,40;gz=boardz(40)
    pavilion=Geometry()
    pavilion.box((gx,gy,gz-.20),(10,9,.48),0,"BurnishedBronze")
    for k in range(37):
        pavilion.box((gx,gy-4.45+k*.247,gz+.1),(9.9,.233,.18),0,"CoolTimber")
    for dx in (-3.7,3.7):
        for dy in (-3.1,3.1):
            x,y=gx+dx,gy+dy
            pavilion.bough((x,y,gz+.15),(x,y,gz+4.15),.22,.17,"RedLacquer",8)
            pavilion.bough((x,y,gz+3.64),(x,y,gz+4.04),.39,.43,"BurnishedBronze",8)
            pavilion.bough((x,y,gz+.2),(x,y,gz+.55),.31,.25,"BurnishedBronze",8)
    for level,rx,ry,rise in ((3.95,5.95,5.4,2.20),(5.57,3.67,3.22,1.62)):
        # Concave roof slopes with lifted corner tips.
        rings=[]
        for row in range(7):
            t=row/6
            ring=[]
            for side in range(4):
                for j in range(12):
                    u=-1+2*j/12
                    q=((1,u),(-u,1),(-1,-u),(u,-1))[side]
                    xx,yy=q
                    rad=1-.86*t
                    edge_lift=(1-t)**2*abs(u)**3*.83
                    h=level+rise*t**1.63 + edge_lift
                    ring.append((gx+rx*rad*xx,gy+ry*rad*yy,gz+h))
            rings.append(ring)
        pavilion.rings(rings,"BlueRoof",False,subm=lambda row,k:"RoofGilt" if row==0 else "BlueRoof" if k%4 else "RidgeMetal")
        for side in range(4):
            for j in (0,3,6,9):
                n=side*12+j
                for a,b in zip(rings,rings[1:]):
                    pavilion.bough(Vector(a[n])+Vector((0,0,.04)),Vector(b[n])+Vector((0,0,.04)),.051,.041,"RoofGilt" if j==0 else "RidgeMetal",5)
    pavilion.bough((gx,gy,gz+7),(gx,gy,gz+8.42),.15,.02,"RoofGilt",8)
    pavilion.object("Deck_PavilionDoubleEaves",col)
    # Brass observation armillary on a separate deck beside the water.
    arm=Geometry(); c=Vector((boardx(-28)-4.0,-28,boardz(-28)+2.35))
    arm.box((c.x,c.y,c.z-2.31),(7.0,7.3,.42),0,"WeatheredLedge")
    for rad,rot,mat in ((2.1,0,"BurnishedBronze"),(1.68,.89,"RoofGilt"),(1.28,-.64,"SignalJade")):
        pts=[c+Vector((rad*cos(t)*cos(rot),rad*cos(t)*sin(rot),rad*sin(t))) for t in [k*TAU/72 for k in range(73)]]
        for a,b in zip(pts,pts[1:]):arm.bough(a,b,.073 if rad>2 else .041,.073 if rad>2 else .041,mat,6)
    arm.object("Observatory_Armillary",col)
    return gx,gy,gz


def botany_templates():
    templates=[]
    for species in range(6):
        g=Geometry();seed=random.Random(100+species)
        if species in (0,1):
            h=6.9 if species==0 else 4.7
            bend=.24 if species==0 else .53
            trunk=[Vector((0,0,0)),Vector((-.26,.12,h*.32)),Vector((bend,.17,h*.63)),Vector((bend+.20,.1,h*.90))]
            for i in range(3):
                g.bough(trunk[i],trunk[i+1],.26*(1-i*.24),.20*(1-i*.33),"PineBark",7)
            for k in range(6 if species==0 else 5):
                a=k*2.36+.24; t=k/5; reach=(1.86-.78*t) if species==0 else (1.60-.72*t)
                base=Vector((bend*t,.13,h*(.36+.095*k)))
                elbow=base+Vector((reach*cos(a)*.68,reach*sin(a)*.68,.12))
                tip=base+Vector((reach*cos(a),reach*sin(a),.60))
                g.bough(base,elbow,.115*(1-t*.5),.072,"PineBark",5)
                g.bough(elbow,tip,.070,.035,"PineBark",5)
                rr=1.55*(1-.42*t)
                g.blob(tip,(rr,rr*.86,.66 if species==0 else .82),7,"PineShadow",k,
                       subm=lambda row,sector:"PineCrown" if row<3 else "PineTips")
            g.blob(trunk[-1]+Vector((0,0,.4)),(.93,.93,.67),7,"PineCrown",1)
        elif species==2:
            for k in range(5):
                a=k*2.4;v=Vector((cos(a)*.68,sin(a)*.58,.53+.17*sin(k)))
                g.bough((0,0,0),v,.042,.023,"PineBark",4)
                g.blob(v,(.61,.54,.49),6,"ShrubSilver",k)
        elif species in (3,4):
            for k in range(10 if species==3 else 7):
                a=k*2.4;tall=.63+seed.random()*.56
                tip=Vector((cos(a)*.66,sin(a)*.66,tall))
                if species==4:
                    g.bough((0,0,0),tip,.021,.004,"FernLeaf",4)
                width=.075 if species==3 else .16
                l=Vector((cos(a+1.571)*width,sin(a+1.571)*width,0))
                mid=tip*.62+Vector((0,0,.21))
                ids=[g.vertex(p,uv) for p,uv in zip((Vector((0,0,0)),mid+l,tip,mid-l),
                                                 ((.5,0),(1,.53),(.5,1),(0,.53)))]
                g.face(ids,"GrassMist" if species==3 else "FernLeaf")
                if species==4:
                    for j in range(1,5):
                        b=tip*(.15*j)
                        leaf=l*(2.2-.29*j)
                        for dir in (-1,1):
                            g.face([g.vertex(p,uv) for p,uv in zip((b,b+leaf*dir+tip*.1,b+tip*.115),
                                                                  ((.25,.13),(.75,.55),(.25,.89)))],"FernLeaf")
        else:
            for k in range(3):
                chain=[Vector((cos(t*.55+k)*.22,sin(t*.55+k)*.22,.23*t)) for t in range(8)]
                for i,(a,b) in enumerate(zip(chain,chain[1:])):
                    g.bough(a,b,.017,.014,"PineBark",4)
                    c=b+Vector((.21*cos(i*2+k),.21*sin(i*2+k),.04))
                    g.face([g.vertex(p,uv) for p,uv in zip((b,c+Vector((-.04,.07,.04)),c+Vector((.09,0,.08)),c-Vector((-.04,.07,.04))),
                                                         ((.5,0),(1,.53),(.5,1),(0,.53)))],"FernLeaf")
        templates.append(g)
    return templates


def plants(col):
    temps=botany_templates()
    names=("CloudPine","MountainPine","SilverShrub","RibbonGrass","CliffFern","RockVine")
    desired=(102,76,95,125,62,40)
    for species,(g,name,count) in enumerate(zip(temps,names,desired)):
        proto=g.object(name+"_000",col)
        for index in range(count):
            for _ in range(48):
                y=R.uniform(-103,105)
                x=riverx(y)+R.choice((-1,1))*(riverwidth(y)+R.uniform(2,73 if species<2 else 30))
                if abs(x-boardx(y))>3.1 and math.hypot(x-boardx(40),y-40)>7.6:break
            obj=proto if index==0 else bpy.data.objects.new(f"{name}_{index:03d}",proto.data)
            if index:col.objects.link(obj)
            sc=R.uniform(.55,1.36) if species<2 else R.uniform(.60,1.70)
            obj.location=(x,y,altitude(x,y)-.07);obj.scale=(sc,sc,sc*R.uniform(.86,1.15))
            obj.rotation_euler.z=R.uniform(0,TAU)
    COUNTS["vegetation_instances"]=dict(zip(names,desired))


def point_object(name,pos,col):
    o=bpy.data.objects.new(name,None);col.objects.link(o);o.location=pos;o.empty_display_size=.50;return o


def unity(p):
    # Standard Blender FBX-to-Unity axis mapping. Named markers permit runtime confirmation.
    return dict(x=round(p[0],4),y=round(p[2],4),z=round(p[1],4))


def routes(col):
    table=[
       (-77,"入谷听水","河道沿崖壁蜿蜒，近岸泥土、苔藓与裸露页岩组成湿润的溪谷。"),
       (-55,"松影叠翠","山松层叠的枝盘伸向光照充足的一侧，在陡峭裸岩之间形成树冠。"),
       (-29,"观星铜仪","三层铜环标记观测方位，铜绿信标沿栈道引向河谷深处。"),
       (-11,"砾洲寻踪","溪流沿河曲切割山麓，在浅滩留下细碎石滩与裸露岩面。"),
       (9,"蕨谷回声","林下蕨类与灌丛聚集在湿润岸边，与坡地松林形成层次。"),
       (26,"悬壳巡航","机械鹦鹉螺的触须和发光核心读取果蝇连接组离线模拟的转向与脉冲。"),
       (40,"云脊观澜阁","双檐亭俯瞰河湾。壳内的神经云来自 166,700 个神经元与 25,088,107 条连接。"),
       (53,"远峰归云","远方山脊层层重叠，透视、空气色与明度共同标示纵深。"),
    ]
    pts=[];cinema=[]
    for i,(y,note,desc) in enumerate(table):
        x=boardx(y);z=boardz(y)+.14;pos=(x,y,z)
        point_object(f"RoutePoint_{i:02d}",pos,col)
        look=(riverx(y+10),y+10,z+1.4)
        yaw=math.degrees(math.atan2(look[0]-x,look[1]-y))
        pts.append(dict(name=note,description=desc,position=unity(pos),yaw=round(yaw,3)))
    flight=[]
    for i,(x,y,z) in enumerate(((-6,-53,11),(-9,-28,14),(-1,-9,10),(1,15,12),(-1,43,13),
                                (-19,48,19),(-17,21,19),(-15,-8,17))):
        point_object(f"FlyPoint_{i:02d}",(x,y,z),col);flight.append(unity((x,y,z)))
    bike=[]
    for i in range(17):
        y=-77+i*2.6
        pos=(boardx(y)+.44,y,boardz(y))
        point_object(f"BikePoint_{i:02d}",pos,col)
        bike.append(unity(pos))
    tour=[unity((boardx(y),y,boardz(y)+.075)) for y in range(-77,54,3)]
    route=dict(playerStart=pts[0]["position"],playerYaw=pts[0]["yaw"],points=pts,flight=flight,tour=tour,bikeRoute=bike)
    write_json(EXPORT/"Route.json",route)
    for name,c,t,lens in [
        ("Overview",(-33,-67,34),(4,9,10),37),("Footbridge",(boardx(-62)+2,-69,7),(boardx(-36),-30,3),40),
        ("Armillary",(boardx(-28)-16,-41,7),(boardx(-28)-3,-27,4),49),
        ("Nautilus",(-17,-1,12.1),(-2.4,-8.8,10.8),50),
        ("Pavilion",(-13,14,9),(boardx(40),41,6.3),48),
        ("Peaks",(-9,35,23),(50,69,33),35),("Water",(4,-68,1.4),(-8,-30,3),35),
        ("Rooftop",(boardx(40)+10,29,13),(boardx(40),40,7.5),42)]:
        cinema.append(dict(name=name,camera=c,target=t,lens=lens))
    write_json(BLEND/"CameraViews.json",cinema)
    return cinema,route


def setup():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version=0
    scene=bpy.context.scene
    scene.render.engine="CYCLES";scene.cycles.samples=8;scene.cycles.use_denoising=True
    scene.render.resolution_x=1280;scene.render.resolution_y=720;scene.render.resolution_percentage=100
    scene.world=bpy.data.worlds.new("World | Pearlescent morning")
    scene.world.use_nodes=True
    nt=scene.world.node_tree;tex=nt.nodes.new("ShaderNodeTexCoord");separate=nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tex.outputs["Generated"],separate.inputs[0])
    ramp=nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color=(.65,.72,.66,1)
    ramp.color_ramp.elements[1].color=(.12,.35,.42,1);ramp.color_ramp.elements[1].position=.80
    nt.links.new(separate.outputs["Z"],ramp.inputs[0]);nt.links.new(ramp.outputs[0],nt.nodes["Background"].inputs["Color"])
    nt.nodes["Background"].inputs["Strength"].default_value=.67
    source=bpy.data.lights.new("Sun | angled dawn","SUN");source.energy=3.6;source.angle=.12;source.color=(1,.81,.62)
    sun=bpy.data.objects.new("Sun_Ambre",source);scene.collection.objects.link(sun)
    sun.rotation_euler=Vector((.62,.44,-.70)).to_track_quat("-Z","Y").to_euler()
    return scene


def main():
    scene=setup();BLEND.mkdir(exist_ok=True)
    configs=[
        ("MossBank",(.18,.28,.15),0,.88,0,"Moss"),("RiverShale",(.31,.32,.26),0,.84,0,"Rock"),
        ("MountainGranite",(.33,.39,.38),0,.86,0,"Rock"),("Loam",(.22,.16,.085),0,.90,0,"Soil"),
        ("CliffSilver",(.36,.43,.43),.12,.82,0,"Rock"),("CliffBasalt",(.22,.31,.32),.09,.82,0,"Rock"),
        ("WeatheredLedge",(.31,.32,.24),.03,.84,0,"Rock"),("LichenMantle",(.18,.27,.16),0,.83,0,"Moss"),
        ("DistantSlate",(.27,.39,.42),0,.94,.09,None),("DistantRidge",(.31,.42,.43),0,.91,.12,None),
        ("DistantLichen",(.28,.37,.33),0,.94,.10,None),("GlacialWater",(.038,.25,.235),.32,.20,0,None),
        ("RiverGlint",(.34,.62,.56),.27,.35,.28,None),("CoolTimber",(.32,.19,.095),.02,.67,0,"Timber"),
        ("WetTimber",(.22,.15,.092),.1,.42,0,"Timber"),("BurnishedBronze",(.42,.22,.09),.72,.32,0,None),
        ("Cable",(.11,.14,.135),.72,.39,0,None),("BeaconLight",(.11,.91,.64),.13,.24,1.85,None),
        ("RedLacquer",(.31,.09,.039),.34,.42,0,None),("BlueRoof",(.057,.14,.157),.52,.37,0,None),
        ("RidgeMetal",(.14,.25,.25),.51,.39,0,None),("RoofGilt",(.69,.37,.12),.69,.35,0,None),
        ("SignalJade",(.11,.70,.51),.27,.30,.88,None),("PineBark",(.18,.12,.074),0,.86,0,"Bark"),
        ("PineCrown",(.047,.145,.107),0,.84,0,"Foliage"),("PineShadow",(.032,.099,.077),0,.85,0,"Foliage"),
        ("PineTips",(.103,.222,.147),0,.79,0,"Foliage"),("ShrubSilver",(.18,.30,.18),0,.81,0,"Foliage"),
        ("GrassMist",(.29,.40,.18),0,.82,0,"Leaf"),("FernLeaf",(.12,.34,.193),0,.83,0,"Leaf"),
    ]
    for row in configs:mkmat(*row)
    land=collection("01 | River and terrain");geology=collection("02 | Weathered formations")
    plants_col=collection("03 | Vegetation");arch=collection("04 | Architecture");routes_col=collection("05 | Tour markers")
    terrain(land);make_peaks(geology);plants(plants_col);walk(arch);cinema,route=routes(routes_col)
    objects=[obj for coll in (land,geology,plants_col,arch,routes_col) for obj in coll.objects]
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:obj.select_set(True)
    bpy.context.view_layer.objects.active=land.objects[0]
    # Static FBX excludes the separately animated Nautilus.
    bpy.ops.export_scene.fbx(filepath=str(EXPORT/"Environment.fbx"),use_selection=True,bake_anim=False,
        object_types={"MESH","EMPTY"},axis_forward="-Z",axis_up="Y",apply_unit_scale=True,
        apply_scale_options="FBX_SCALE_ALL",use_triangles=True,add_leaf_bones=False,path_mode="AUTO",
        colors_type="LINEAR")
    write_json(EXPORT/"MaterialPalette.json",dict(materials=PALETTE))
    bpy.ops.export_scene.gltf(filepath=str(EXPORT/"Landscape.glb"),use_selection=True,export_format="GLB",
        export_animations=False,export_cameras=False,export_lights=False)
    with bpy.data.libraries.load(str(BLEND.parent/"Nautilus.blend"),link=False) as (source,target):
        target.collections=["Nautilus_Rig"]
    actor_col=target.collections[0];scene.collection.children.link(actor_col)
    actor=bpy.data.objects.get("Nautilus");actor.location=(-2.4,-8.8,10.5);actor.rotation_euler.z=math.radians(-65)
    scene.frame_start=1;scene.frame_end=360;scene.render.fps=30;scene.frame_set(1)
    camera=bpy.data.cameras.new("Camera");cam=bpy.data.objects.new("Camera_Cinema",camera);scene.collection.objects.link(cam);scene.camera=cam
    setview=cinema[0];cam.location=setview["camera"];cam.rotation_euler=(Vector(setview["target"])-cam.location).to_track_quat("-Z","Y").to_euler()
    camera.lens=setview["lens"];camera.clip_end=1000
    for scr in bpy.data.screens:
        for area in scr.areas:
            if area.type=="VIEW_3D":
                area.spaces.active.region_3d.view_perspective="CAMERA";area.spaces.active.clip_end=1000
    for o in bpy.context.selected_objects:o.select_set(False)
    tri_counts={}; part_counts={}; item_counts={}
    for o in scene.objects:
        if o.type!="MESH":continue
        cat=o.users_collection[0].name
        me=o.data;me.calc_loop_triangles();triangles=len(me.loop_triangles)
        tri_counts[cat]=tri_counts.get(cat,0)+triangles
        if cat!="Nautilus_Rig":
            part_counts[me.name]=triangles;item_counts[me.name]=item_counts.get(me.name,0)+1
    env_total=sum(v for k,v in tri_counts.items() if k!="Nautilus_Rig")
    by_mesh=[dict(name=name,tris=triangles,instances=item_counts[name]) for name,triangles in part_counts.items()]
    rule="Sum of triangulated polygons of all exported render meshes at LOD0, including every placed instance."
    report=dict(span_m=[224,224],triangles_including_instances=sum(tri_counts.values()),by_collection=tri_counts,
                landscape_triangles=env_total,counts=COUNTS,PBR_texture_sets=7,texture_size=[512,512],actor_position=list(actor.location),
                heightmap_description="224m east-west and north-south; procedural constrained river valley")
    write_json(BLEND/"EnvironmentStats.json",report)
    mesh=land.objects.get("Terrain_Yunji_224m").data
    min_y=min(v.co.z for v in mesh.vertices);max_y=max(v.co.z for v in mesh.vertices)
    write_heightmap(min_y,max_y)
    def triplet(p):
        return [p["x"],p["y"],p["z"]]
    vp=[dict(id=f"vp_{i:02d}",name=q["name"],description=q["description"],position=triplet(q["position"]),
             yaw=q["yaw"],kind=("rock","plant","platform","rock","plant","nautilus","platform","rock")[i])
        for i,q in enumerate(route["points"])]
    manifest=dict(bounds=dict(min=[-112,min_y,-112],max=[112,max_y,112]),
        heightmap=dict(file="heightmap_1025.png",size=1025,origin=[-112,-112],extent=[224,224],minY=min_y,maxY=max_y),
        playerStart=dict(position=triplet(route["playerStart"]),yaw=route["playerYaw"]),viewpoints=vp,
        overlook=dict(position=[-4,22,36],yaw=-18,pitch=15),tour=[triplet(p) for p in route["tour"]],
        nautilusAnchor=dict(position=[-2.4,10.5,-8.8],yaw=-65,scale=1.0),
        bikeRoute=[triplet(p) for p in route["bikeRoute"]],bikeBoardwalkWidthM=3.86,
        lighting=dict(sunny=dict(sunRotation=[38,-28,0],sunColor=[1,.93,.78],fogColor=[.63,.75,.75],
                        sunIntensity=1.20,fogDensity=.0037,fogHeight=8,heightFalloff=.037),
                      mist=dict(sunRotation=[35,-32,0],sunColor=[.84,.92,1],fogColor=[.68,.77,.78],
                        sunIntensity=.92,fogDensity=.0082,fogHeight=12,heightFalloff=.050)),
        stats=dict(trianglesTotalWithInstances=env_total,perObject=by_mesh,countingRule=rule,
                   vegetation=COUNTS["vegetation_instances"],rockVariants=COUNTS["rock_variants"]))
    write_json(EXPORT/"landscape_manifest.json",manifest)
    with (EXPORT/"geometry_inventory.csv").open("w",encoding="utf-8-sig",newline="") as stream:
        rows=csv.writer(stream);rows.writerow(("Mesh","TrianglesPerCopy","Instances","TrianglesTotal"))
        rows.writerows((row["name"],row["tris"],row["instances"],row["tris"]*row["instances"]) for row in by_mesh)
    # Pre-pack image pixels so the .blend opens on a machine without the relative directories.
    for img in bpy.data.images:
        if img.source=="FILE" and not img.packed_file:
            fle=PBR/Path(img.filepath).name
            if fle.exists():
                img.filepath=str(fle);img.pack()
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND/"Landscape.blend"),compress=True)
    finalizer=importlib.util.spec_from_file_location("finalize_landscape", Path(__file__).with_name("finalize_landscape.py"))
    package=importlib.util.module_from_spec(finalizer)
    finalizer.loader.exec_module(package)
    package.bundle(ROOT)
    print(json.dumps(report,ensure_ascii=True))


if __name__=="__main__":main()

