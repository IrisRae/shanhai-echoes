using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Web.Script.Serialization;
using System.Windows.Media.Imaging;

// Load with PowerShell Add-Type referencing System.Drawing, System.Web.Extensions,
// PresentationCore, WindowsBase and System.Xaml, then invoke RoutePlan.Draw(projectRoot).
public static class RoutePlan
{
    public class Vec { public double x, y, z; }
    public class Stop { public string name; public Vec position; }
    public class Routes { public Vec[] tour, bikeRoute; public Stop[] points; }
    public class FlightPoint { public double[] position; }
    public class FlightClip { public int seed; public FlightPoint[] samples; }
    public class Heights { public int size; public double minY, maxY; public double[] origin, extent; }
    public class Manifest { public Heights heightmap; public double bikeLengthM; }
    const int Left = 74, Top = 135, Size = 987, Right = 1122;
    static Color Ink = C("233C39"), Sub = C("50655E"), Paper = C("FAF9F2"),
                 Rule = C("BDCAC0"), Walk = C("924522"), Bike = C("FFD650"), Fly = C("693F82");
    static Color C(string hex) { return ColorTranslator.FromHtml("#" + hex); }
    static PointF Coord(double x, double z, Heights h)
    {
        return new PointF((float)(Left + (x - h.origin[0]) * Size / h.extent[0]),
                          (float)(Top + Size - (z - h.origin[1]) * Size / h.extent[1]));
    }
    static void Text(Graphics g, string text, float x, float y, float px, Color color,
                     bool bold = false, bool chinese = true, StringAlignment align = StringAlignment.Near)
    {
        using (var font = new Font(chinese ? "Microsoft YaHei" : "Arial", px,
                                   bold ? FontStyle.Bold : FontStyle.Regular, GraphicsUnit.Pixel))
        using (var b = new SolidBrush(color))
        using (var format = (StringFormat)StringFormat.GenericTypographic.Clone())
        {
            format.Alignment = align;
            g.DrawString(text, font, b, x, y, format);
        }
    }
    static Pen Pen(Color c, float w)
    {
        return new Pen(c,w) { LineJoin=LineJoin.Round, StartCap=LineCap.Round, EndCap=LineCap.Round };
    }
    static void Line(Graphics g, Color c, float w, float x, float y, float xx, float yy)
    {
        using(var p=Pen(c,w)) g.DrawLine(p,x,y,xx,yy);
    }
    static Color[] ramp = { C("DFE9CD"), C("C7D8B9"), C("9ABAA9"), C("70978C"), C("91A49A"), C("C0C3AB"), C("E5DDC0") };
    static double[] levels = { -1.65, 2, 7, 14, 24, 34, 45 };
    static byte Byte(double d) { return (byte)Math.Max(0,Math.Min(255,Math.Round(d))); }
    static Color Elevation(double h, double shade)
    {
        int i=0;
        while(i<levels.Length-2 && h>levels[i+1]) i++;
        double t=Math.Max(0,Math.Min(1,(h-levels[i])/(levels[i+1]-levels[i])));
        Color a=ramp[i],b=ramp[i+1];
        return Color.FromArgb(Byte((a.R+(b.R-a.R)*t)*shade), Byte((a.G+(b.G-a.G)*t)*shade),
                              Byte((a.B+(b.B-a.B)*t)*shade));
    }
    static Bitmap Relief(string path, Heights h)
    {
        byte[] data;
        int n=h.size;
        using(var file=File.OpenRead(path))
        {
            var frame=new PngBitmapDecoder(file,BitmapCreateOptions.PreservePixelFormat,BitmapCacheOption.OnLoad).Frames[0];
            if(frame.PixelWidth!=n || frame.PixelHeight!=n ||
               frame.Format!=System.Windows.Media.PixelFormats.Gray16) throw new InvalidDataException("Unexpected heightmap format");
            data=new byte[n*n*2];
            frame.CopyPixels(data,n*2,0);
        }
        var elev=new float[n*n];
        for(int i=0;i<elev.Length;i++) elev[i]=(float)(h.minY+(data[i*2]+data[2*i+1]*256)*(h.maxY-h.minY)/65535);
        var result=new Bitmap(n,n,PixelFormat.Format24bppRgb);
        var locked=result.LockBits(new Rectangle(0,0,n,n),ImageLockMode.WriteOnly,PixelFormat.Format24bppRgb);
        var rgb=new byte[locked.Stride*n];
        double step=h.extent[0]/(n-1);
        for(int y=0;y<n;y++)
        {
            int sy=n-1-y;
            int y0=Math.Max(0,sy-1)*n, y1=Math.Min(n-1,sy+1)*n;
            double z=h.origin[1]+sy*step;
            double water=.03+.05*Math.Sin(.082*z);
            for(int x=0;x<n;x++)
            {
                int i=sy*n+x,k=y*locked.Stride+3*x;
                double v=elev[i];
                double dx=(elev[sy*n+Math.Min(n-1,x+1)]-elev[sy*n+Math.Max(0,x-1)])/(2*step);
                double dz=(elev[y1+x]-elev[y0+x])/(2*step);
                double lit=(.46*dx-.56*dz+.69)/Math.Sqrt(1+dx*dx+dz*dz);
                double shade=.83+.23*lit;
                // Distance to a five-metre contour, evaluated in pixel space.
                if(v>2.5)
                {
                    double d=Math.Abs(v-5*Math.Round(v/5))/(.001+Math.Sqrt(dx*dx+dz*dz)*step);
                    shade*=1-.31*Math.Max(0,1-d/.88);
                }
                Color c;
                if(v<water)
                {
                    double deep=Math.Max(0,Math.Min(1,(water-v)/1.7));
                    c=Color.FromArgb(Byte(139-43*deep),Byte(195-31*deep),Byte(182-27*deep));
                } else c=Elevation(v,shade);
                rgb[k]=c.B;rgb[k+1]=c.G;rgb[k+2]=c.R;
            }
        }
        Marshal.Copy(rgb,0,locked.Scan0,rgb.Length);
        result.UnlockBits(locked);
        return result;
    }
    static void Trace(Graphics g,PointF[] points,int kind)
    {
        using(var outline=Pen(Color.FromArgb(232,Paper),kind==0?10:7))
        using(var p=Pen(kind==0?Walk: kind==1?Bike:Fly,kind==0?6.5f:3.5f))
        {
            if(kind!=1)g.DrawLines(outline,points);
            if(kind==1)p.DashPattern=new float[]{2.0f,1.9f};
            if(kind==2)p.DashPattern=new float[]{3.0f,1.6f};
            g.DrawLines(p,points);
        }
    }
    static void Number(Graphics g,int num,float x,float y,float r)
    {
        using(var background=new SolidBrush(Ink))
        using(var frame=Pen(Paper,2.4f))
        {
            g.FillEllipse(background,x-r,y-r,2*r,2*r);
            g.DrawEllipse(frame,x-r,y-r,2*r,2*r);
        }
        Text(g,num.ToString(),x,y-r*.72f,r*1.3f,Color.White,true,false,StringAlignment.Center);
    }
    static void RuleAt(Graphics g,int y) { Line(g,Rule,1,Right,y,1687,y); }
    public static void Draw(string projectRoot)
    {
        var src=Path.Combine(projectRoot,"Blender","Landscape","export");
        var json=new JavaScriptSerializer();
        var m=json.Deserialize<Manifest>(File.ReadAllText(Path.Combine(src,"landscape_manifest.json")));
        var r=json.Deserialize<Routes>(File.ReadAllText(Path.Combine(src,"Route.json")));
        var clip=json.Deserialize<FlightClip>(File.ReadAllText(Path.Combine(projectRoot,"Process","Nautilus","flight_sample.json")));
        var h=m.heightmap;
        using(var page=new Bitmap(1750,1200,PixelFormat.Format24bppRgb))
        using(var g=Graphics.FromImage(page))
        using(var terrain=Relief(Path.Combine(src,"heightmap_1025.png"),h))
        {
            g.Clear(Paper); g.SmoothingMode=SmoothingMode.AntiAlias;
            g.InterpolationMode=InterpolationMode.HighQualityBicubic;
            g.TextRenderingHint=TextRenderingHint.AntiAliasGridFit;
            Text(g,"云脊河谷",Left,31,57,Ink,true);
            Text(g,"地形与漫游路线",340,48,35,Ink);
            Text(g,"地形范围  224 × 224 m",1687,52,24,Sub,false,true,StringAlignment.Far);
            Line(g,Ink,2,Left,112,1687,112);
            g.DrawImage(terrain,new Rectangle(Left,Top,Size,Size));
            // Grid and tick labels in Unity world coordinates (+Z north).
            for(int t=-100;t<=100;t+=50)
            {
                var p=Coord(t,t,h);
                Line(g,Color.FromArgb(48,Paper),1,p.X,Top,p.X,Top+Size);
                Line(g,Color.FromArgb(48,Paper),1,Left,p.Y,Left+Size,p.Y);
                Line(g,Sub,1.5f,p.X,Top+Size,p.X,Top+Size+5);
                Text(g,t.ToString(),p.X,Top+Size+10,18,Sub,false,false,StringAlignment.Center);
                Text(g,t.ToString(),Left-11,p.Y-10,18,Sub,false,false,StringAlignment.Far);
            }
            Trace(g,clip.samples.Select(v=>Coord(v.position[0],v.position[2],h)).ToArray(),2);
            Trace(g,r.tour.Select(v=>Coord(v.x,v.z,h)).ToArray(),0);
            Trace(g,r.bikeRoute.Select(v=>Coord(v.x,v.z,h)).ToArray(),1);
            for(int i=0;i<r.points.Length;i++)
            {
                var p=Coord(r.points[i].position.x,r.points[i].position.z,h);
                using(var brush=new SolidBrush(Ink))g.FillEllipse(brush,p.X-4,p.Y-4,8,8);
                float xx=p.X+32;
                Line(g,Paper,5,p.X+3,p.Y,xx-8,p.Y);
                Line(g,Ink,2,p.X+3,p.Y,xx-8,p.Y);
                Number(g,i+1,xx,p.Y,14);
            }
            using(var edge=Pen(C("668077"),1.5f))g.DrawRectangle(edge,Left,Top,Size,Size);
            // The arrow denotes positive Z in the project rather than geodetic north.
            int nx=Left+56, ny=Top+40;
            Text(g,"N",nx,ny-17,23,Ink,true,false,StringAlignment.Center);
            using(var b=new SolidBrush(Ink))
                g.FillPolygon(b,new[]{new Point(nx,ny+12),new Point(nx+10,ny+47),new Point(nx,ny+39),new Point(nx-10,ny+47)});
            float scale=(float)(40*Size/h.extent[0]), sx=Left+27,sy=Top+Size-41;
            using(var b=new SolidBrush(Color.FromArgb(230,Paper)))g.FillRectangle(b,sx-9,sy-29,scale+49,52);
            Line(g,Ink,4,sx,sy,sx+scale,sy);
            for(int i=0;i<=2;i++)
            {
                float tx=sx+i*scale/2;
                Line(g,Ink,2,tx,sy-6,tx,sy+4);
                Text(g,i==2?"40 m":(i*20).ToString(),tx,sy-25,16,Ink,false,false);
            }
            Text(g,"场景坐标（m）",Left+Size,1163,18,Sub,false,true,StringAlignment.Far);
            Text(g,"路线图例",Right,136,34,Ink,true);
            string[] legend={"沿岸栈道步行","鹈鹕骑行共用段","机械鹦鹉螺飞行样例"};
            string[] notes={"沿东岸由南向北游览","入口至松林北段，长 "+m.bikeLengthM.ToString("0.0")+" m","种子 "+clip.seed+"，66 秒航迹的水平投影"};
            for(int i=0;i<3;i++)
            {
                int y=210+i*82;
                var mark=new[]{new PointF(Right+2,y+18),new PointF(Right+78,y+18)};
                if(i==1)Trace(g,mark,0);
                Trace(g,mark,i);
                Text(g,legend[i],Right+99,y-7,27,Ink,true);
                Text(g,notes[i],Right+100,y+32,21,Sub);
            }
            RuleAt(g,467);
            Text(g,"沿途站点",Right,488,34,Ink,true);
            for(int i=0;i<r.points.Length;i++)
            {
                int x=Right+17+(i/4)*285,y=584+(i%4)*55;
                Number(g,i+1,x,y,15);
                Text(g,r.points[i].name,x+29,y-18,26,Ink);
            }
            RuleAt(g,801);
            Text(g,"地形高程",Right,820,34,Ink,true);
            const int gx=Right,gy=890,gw=559;
            for(int x=0;x<gw;x++)
            {
                double v=h.minY+(h.maxY-h.minY)*x/(gw-1);
                Line(g,Elevation(v,1),1.7f,gx+x,gy,gx+x,gy+27);
            }
            Text(g,h.minY.ToString("0.00")+" m",gx,928,21,Ink,false,false);
            Text(g,h.maxY.ToString("0.00")+" m",gx+gw,928,21,Ink,false,false,StringAlignment.Far);
            Line(g,C("5FA399"),9,Right+3,1001,Right+44,1001);
            Text(g,"河面",Right+60,984,24,Ink);
            Line(g,C("708A72"),2,Right+190,1001,Right+235,1001);
            Text(g,"等高距 5 m",Right+251,984,24,Ink);
            RuleAt(g,1046);
            Text(g,"工程高度图  1025 × 1025",Right,1070,22,Sub);
            Text(g,"坐标方向  +X 向东，+Z 向北",Right,1110,22,Sub);
            var dest=Path.Combine(projectRoot,"Process","Landscape");
            Directory.CreateDirectory(dest);
            page.SetResolution(200,200);
            page.Save(Path.Combine(dest,"route_plan.png"),ImageFormat.Png);
        }
    }
}
