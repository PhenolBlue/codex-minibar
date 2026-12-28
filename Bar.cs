using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text;
using System.Windows.Forms;
using System.Windows.Automation;
using System.Runtime.InteropServices;
using System.Threading;
using A=System.Windows.Automation.AutomationElement;
class Bar:Form {
 [DllImport("user32.dll")]static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")]static extern uint GetWindowThreadProcessId(IntPtr h,out uint id);
 [DllImport("user32.dll")]static extern bool SetProcessDpiAwarenessContext(IntPtr v);
 [DllImport("user32.dll")]static extern uint GetDpiForWindow(IntPtr h);
 [DllImport("user32.dll")]static extern bool IsIconic(IntPtr h);
 [DllImport("user32.dll")]static extern bool GetWindowRect(IntPtr h,out R rect);
 struct R{public int l,t,r,b;}
 NotifyIcon tray=new NotifyIcon(); Process worker;string label=""; volatile bool closing;
 IntPtr host; R origin; Rectangle box; bool active;
 protected override bool ShowWithoutActivation{get{return true;}}
 protected override CreateParams CreateParams{get{var p=base.CreateParams;p.ExStyle|=0x080800A0;return p;}}
 Bar(){
  FormBorderStyle=FormBorderStyle.None;ShowInTaskbar=false;TopMost=true;DoubleBuffered=true;Text="Codex MiniBar";
  BackColor=Color.FromArgb(30,39,51); ForeColor=Color.FromArgb(133,249,214);
  tray.Icon=SystemIcons.Information;tray.Text="Codex MiniBar · 右键退出";
  var menu=new ContextMenuStrip();menu.Items.Add("自动配色",null,(s,e)=>theme=0);menu.Items.Add("浅色背景",null,(s,e)=>theme=1);menu.Items.Add("深色背景",null,(s,e)=>theme=2);menu.Items.Add("退出 Codex MiniBar",null,(s,e)=>Application.Exit());
  tray.ContextMenuStrip=menu;tray.Visible=true;
  string python=File.ReadAllText(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"python.path")).Trim();
  if(!File.Exists(python)){MessageBox.Show("Python not found. Run install.ps1 again.");Environment.Exit(1);}
  var psi=new ProcessStartInfo(python,"-I -B stats.py");
  psi.WorkingDirectory=AppDomain.CurrentDomain.BaseDirectory;psi.UseShellExecute=false;psi.CreateNoWindow=true;
  psi.RedirectStandardInput=true;psi.RedirectStandardOutput=true;psi.StandardOutputEncoding=Encoding.UTF8;
  worker=Process.Start(psi);
  var handle=Handle;
  var timer=new System.Windows.Forms.Timer{Interval=90};
  timer.Tick+=(s,e)=>{R r;if(!active||GetForegroundWindow()!=host||IsIconic(host)||!GetWindowRect(host,out r)||origin.r-origin.l!=r.r-r.l||origin.b-origin.t!=r.b-r.t){Hide();return;}
    var b=box;b.Offset(r.l-origin.l,r.t-origin.t);if(Bounds!=b)Bounds=b;if(!Visible){Show();dirty=true;}if(dirty)Render();};
  timer.Start();
  Application.ApplicationExit+=(s,e)=>{closing=true;tray.Visible=false;tray.Dispose();worker.StandardInput.Close();};
  new Thread(Loop){IsBackground=true}.Start();
 }
 void Loop(){
  while(!closing){
   try{Scan();}catch(Exception){if(!closing)BeginInvoke((Action)(()=>active=false));}
   Thread.Sleep(1100);
  }
 }
 void Scan(){
  var h=GetForegroundWindow();uint id;GetWindowThreadProcessId(h,out id);
  using(var p=Process.GetProcessById((int)id)){if(!p.ProcessName.Equals("ChatGPT",StringComparison.OrdinalIgnoreCase)&&!p.ProcessName.Equals("Codex",StringComparison.OrdinalIgnoreCase))return;}
  R r;GetWindowRect(h,out r);
  var a=A.FromHandle(h);
  var doc=a.FindFirst(TreeScope.Descendants,new PropertyCondition(A.ControlTypeProperty,ControlType.Document));
  if(doc==null){BeginInvoke((Action)(()=>active=false));return;}
  string name=doc.Current.Name.Trim();
  var edit=doc.FindFirst(TreeScope.Descendants,new AndCondition(new PropertyCondition(A.ControlTypeProperty,ControlType.Edit),new OrCondition(new PropertyCondition(A.NameProperty,"和 Codex 一起工作"),new PropertyCondition(A.NameProperty,"Work with Codex"))));
  if(edit==null){BeginInvoke((Action)(()=>active=false));return;}
  var e=edit.Current.BoundingRectangle;
  worker.StandardInput.WriteLine(Convert.ToBase64String(Encoding.UTF8.GetBytes(name)));worker.StandardInput.Flush();
  string value=worker.StandardOutput.ReadLine();
  double scale=GetDpiForWindow(h)/96.0;
  if(string.IsNullOrEmpty(value)||e.IsEmpty||scale<=0){BeginInvoke((Action)(()=>active=false));return;}
  int height=(int)Math.Round(24*scale), width=(int)Math.Round(DesignWidth(value)*scale);
  int y=r.b-height-(int)(3*scale),x=(int)(e.Left+(e.Width-width)/2);
  var marker=doc.FindAll(TreeScope.Descendants,new PropertyCondition(A.ControlTypeProperty,ControlType.Image));
  foreach(AutomationElement im in marker){
   string title=im.Current.Name??"";
   if(!title.StartsWith("上下文用量")&&!title.StartsWith("Context usage"))continue;
   var m=im.Current.BoundingRectangle;
   if(m.IsEmpty||m.Top<e.Bottom||m.Left<e.Left||m.Right>e.Right)continue;
   double center=m.Top+m.Height/2;
   double left=e.Left+97*scale;
   // Reserve actual width of permission / add buttons, including localized captions.
   var buttons=doc.FindAll(TreeScope.Descendants,new PropertyCondition(A.ControlTypeProperty,ControlType.Button));
   foreach(AutomationElement button in buttons){
    var b=button.Current.BoundingRectangle;
    if(!b.IsEmpty && b.Top<=center && b.Bottom>=center && b.Right<m.Left && b.Right>left && b.Left>=e.Left-16*scale)left=b.Right;
   }
   int free=(int)Math.Floor(m.Left-left-12*scale);
   if(free<(DesignWidth(value)-24)*scale*.89)continue;
   width=Math.Min(width,free);
   x=(int)Math.Round((left+m.Left-width)/2);
   y=(int)Math.Round(center-height/2.0);break;
  }
  if(e.Width<width||y<e.Bottom||y+height>r.b){BeginInvoke((Action)(()=>active=false));return;}
  BeginInvoke((Action)(()=>{host=h;origin=r;active=true;box=new Rectangle(x,y,width,height);label=value;dirty=true;}));
 }
 [StructLayout(LayoutKind.Sequential,Pack=1)]
 struct Blend { public byte op,flags,alpha,format; }
 [DllImport("user32.dll")] static extern IntPtr GetDC(IntPtr h);
 [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr h,IntPtr dc);
 [DllImport("gdi32.dll")] static extern uint GetPixel(IntPtr dc,int x,int y);
 [DllImport("gdi32.dll")] static extern IntPtr CreateCompatibleDC(IntPtr dc);
 [DllImport("gdi32.dll")] static extern IntPtr SelectObject(IntPtr dc,IntPtr obj);
 [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr obj);
 [DllImport("gdi32.dll")] static extern bool DeleteDC(IntPtr dc);
 [DllImport("user32.dll",SetLastError=true)]static extern bool UpdateLayeredWindow(IntPtr hwnd,IntPtr dest,ref Point dst,ref Size size,IntPtr src,ref Point pt,uint key,ref Blend blend,uint flags);
 bool dirty=true,verified; int theme;
 bool Dark(){
  if(theme!=0)return theme==2;
  var dc=GetDC(IntPtr.Zero);
  var rgb=GetPixel(dc,Left-4,Top+Height/2);
  ReleaseDC(IntPtr.Zero,dc);
  return ((rgb&255)*299+((rgb>>8)&255)*587+((rgb>>16)&255)*114)<144000;
 }
 // Use the actual ink of a zero as the alignment reference for every font.
 sealed class Face: IDisposable {
  readonly FontFamily family;
  readonly float scale,cy;
  public Face(string name,string reference,float inkHeight){
   try{family=new FontFamily(name);}catch(ArgumentException){family=new FontFamily("Segoe UI");}
   using(var path=Outline(reference)){
    var b=path.GetBounds();
    scale=inkHeight/b.Height; cy=b.Top+b.Height/2;
   }
  }
  GraphicsPath Outline(string s){
   var path=new GraphicsPath();
   path.AddString(s,family,(int)FontStyle.Regular,1024,PointF.Empty,StringFormat.GenericTypographic);
   return path;
  }
  public float Text(Graphics g,Brush brush,string s,float x,float y,bool right=false){
   using(var path=Outline(s)){
    var b=path.GetBounds();
    float left=x-(right?b.Width*scale:0);
    using(var m=new Matrix(scale,0,0,scale,left-b.Left*scale,y-cy*scale))path.Transform(m);
    g.FillPath(brush,path);
    return b.Width*scale;
   }
  }
  public void Dispose(){family.Dispose();}
 }
 static void Pulse(Graphics g,Color accent,float x,float y){
  var state=g.Save();
  g.TranslateTransform(x,y);
  using(var p=new GraphicsPath())
  using(var pen=new Pen(accent,1.38f)){
   pen.StartCap=pen.EndCap=LineCap.Round;
   pen.LineJoin=LineJoin.Round;
   p.AddLine(0,0,2.45f,0);
   p.AddBezier(2.45f,0,3.1f,0,3.15f,-.17f,3.45f,-.95f);
   p.AddLine(3.45f,-.95f,4.75f,-4.4f);
   p.AddBezier(4.75f,-4.4f,4.91f,-4.82f,5.22f,-4.82f,5.37f,-4.4f);
   p.AddLine(5.37f,-4.4f,8.43f,4.4f);
   p.AddBezier(8.43f,4.4f,8.58f,4.82f,8.89f,4.82f,9.05f,4.4f);
   p.AddLine(9.05f,4.4f,10.35f,.95f);
   p.AddBezier(10.35f,.95f,10.65f,.17f,10.7f,0,11.35f,0);
   p.AddLine(11.35f,0,13.8f,0);
   g.DrawPath(pen,p);
  }
  g.Restore(state);
 }
 static int DesignWidth(string text){return text.Split('|').Length==5?397:330;}
 static Bitmap PaintStrip(string text,int width,int height,bool dark){
  var bmp=new Bitmap(width,height,PixelFormat.Format32bppPArgb);
  var parts=text.Split('|');
  if(parts.Length!=4 && parts.Length!=5)return bmp;
  bool plus=parts.Length==5;
  float k=Math.Min(height/24f,width/(DesignWidth(text)-24f));
  float squeeze=Math.Max(0,Math.Min(1,(DesignWidth(text)-width/k)/24));
  // Keep the number and label sizes intact as the available gutter narrows.
  float x1=4*squeeze,x2=8*squeeze,x3=13*squeeze,x4=19*squeeze,x5=24*squeeze;
  float y=height/(2*k);
  Color ink=dark?Color.FromArgb(226,229,232):Color.FromArgb(48,53,59);
  Color quiet=dark?Color.FromArgb(162,167,175):Color.FromArgb(106,111,119);
  Color accent=dark?Color.FromArgb(80,211,176):Color.FromArgb(0,142,111);
  using(var g=Graphics.FromImage(bmp))
  using(var num=new Face("Segoe UI","0",9f))
  using(var bold=new Face("Segoe UI Semibold","0",9f))
  using(var unit=new Face("Segoe UI","0",8.2f))
  using(var han=new Face("Microsoft YaHei UI","输入缓存周余",10.4f))
  using(var primary=new SolidBrush(ink))
  using(var secondary=new SolidBrush(quiet))
  using(var rule=new SolidBrush(Color.FromArgb(76,quiet))){
   g.SmoothingMode=SmoothingMode.AntiAlias;
   g.PixelOffsetMode=PixelOffsetMode.Half;
   g.ScaleTransform(k,k);
   float speedWidth=bold.Text(g,primary,parts[0],53,y,true);
   Pulse(g,accent,Math.Min(16,53-speedWidth-20),y);
   unit.Text(g,secondary,"tok/s",58,y+.1f);
   g.FillRectangle(rule,(float)Math.Round((93-x1)*k)/k,y-5,1/k,10);
   han.Text(g,secondary,"输入",105-x2,y);
   num.Text(g,primary,parts[1],132-x2,y);
   han.Text(g,secondary,"缓存",183-x3,y);
   num.Text(g,primary,parts[2],210-x3,y);
   g.FillRectangle(rule,(float)Math.Round((254-x4)*k)/k,y-5,1/k,10);
   if(plus){
    unit.Text(g,secondary,"5h",265-x5,y);
    han.Text(g,secondary,"余",280-x5,y);
    num.Text(g,primary,parts[3],295-x5,y);
   }
   float weekX=(plus?332:265)-x5;
   han.Text(g,secondary,"周余",weekX,y);
   num.Text(g,primary,parts[parts.Length-1],weekX+27,y);
  }
  return bmp;
 }
 void Render(){
  bool dark=Dark();
  using(var bmp=PaintStrip(label,Width,Height,dark)){
   var dc=CreateCompatibleDC(IntPtr.Zero);var hb=bmp.GetHbitmap(Color.FromArgb(0));
   var old=SelectObject(dc,hb);var dst=Location;var size=Size;var pt=Point.Empty;
   var alpha=new Blend{alpha=255,format=1};
   bool ok=UpdateLayeredWindow(Handle,IntPtr.Zero,ref dst,ref size,dc,ref pt,0,ref alpha,2);
   SelectObject(dc,old);DeleteObject(hb);DeleteDC(dc);
   dirty=!ok;
   if(ok&&!verified){verified=true;try{
    File.WriteAllText(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"layout.txt"),Width+"x"+Height+" "+(label.Split('|').Length==5?"plus":"weekly")+" rendered");
   }catch{}}
  }
 }
 static void Preview(){
  string[] samples={"31.9|23.60M|97.8%|45%","31.9|23.60M|97.8%|82%|45%","9.1|186.7K|99.9%|100%","125.7|941.5M|100%|100%|100%","—|1.00K|—|—|—"};
  foreach(float scale in new float[]{1,1.25f,1.5f,2}){
   int w=(int)(416*scale),h=(int)(34*scale);
   using(var b=new Bitmap(w,h*samples.Length*2))
   using(var g=Graphics.FromImage(b))
   using(var bg=new SolidBrush(Color.FromArgb(35,35,36))){
    g.Clear(Color.White);g.FillRectangle(bg,0,h*samples.Length,w,h*samples.Length);
    for(int i=0;i<2*samples.Length;i++){
     var text=samples[i%samples.Length];
     using(var bar=PaintStrip(text,(int)(DesignWidth(text)*scale),(int)(24*scale),i>=samples.Length))
      g.DrawImageUnscaled(bar,(w-bar.Width)/2,i*h+(h-bar.Height)/2);
    }
    b.Save("check"+(int)(scale*100)+".png",ImageFormat.Png);
   if(scale==1.5f){
    using(var comparison=new Bitmap(w,h*4))
    using(var canvas=Graphics.FromImage(comparison)){
     canvas.DrawImageUnscaled(b,0,0);
     canvas.DrawImageUnscaled(b,0,-3*h);
     canvas.DrawImage(b,new Rectangle(0,0,w,h*2),new Rectangle(0,0,w,h*2),GraphicsUnit.Pixel);
     comparison.Save("styles.png",ImageFormat.Png);
    }
   }
   }
  }
 }
 [STAThread] static void Main(string[] args){if(args.Length>0){Preview();return;}
  bool first;using(var mutex=new Mutex(true,"Local\\CodexMiniBar",out first)){
   if(!first)return;SetProcessDpiAwarenessContext(new IntPtr(-4));Application.EnableVisualStyles();
   var bar=new Bar();Application.Run();GC.KeepAlive(bar);
  }
 }
}



