using System;
using System.Drawing;
using System.Windows.Forms;
using System.Media;
using System.Runtime.InteropServices;

namespace KtbAlerts {
 sealed class Toast:Form {
    [DllImport("user32.dll")] static extern bool ReleaseCapture();
    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr h,int message,int wp,int lp);
    readonly Timer timer=new Timer();
    protected override bool ShowWithoutActivation {get{return true;}}
    protected override CreateParams CreateParams {
        get{var p=base.CreateParams;p.ExStyle|=0x08000000;return p;}
    }
    protected override void Dispose(bool disposing){if(disposing)timer.Dispose();base.Dispose(disposing);}
    public Toast(Options options,string condition,Quote quote,bool preview,Action<Point> moved){
        FormBorderStyle=FormBorderStyle.None;
        ShowInTaskbar=false;TopMost=true;StartPosition=FormStartPosition.Manual;
        BackColor=Color.FromArgb(17,33,52);
        var accent=quote.Basis>=0?Color.FromArgb(255,174,106):Color.FromArgb(98,217,221);
        ClientSize=new Size(432,190);
        var area=Screen.PrimaryScreen.WorkingArea;
        foreach(var screen in Screen.AllScreens)
            if(screen.WorkingArea.Contains(options.Left,options.Top))area=screen.WorkingArea;
        Location=options.Left==int.MinValue?new Point(area.Right-Width-18,area.Bottom-Height-18):
            new Point(Math.Max(area.Left,Math.Min(options.Left,area.Right-Width)),Math.Max(area.Top,Math.Min(options.Top,area.Bottom-Height)));
        MouseEventHandler drag=delegate(object sender,MouseEventArgs e){
            if(e.Button!=MouseButtons.Left)return;
            timer.Stop(); ReleaseCapture(); SendMessage(Handle,0xA1,2,0);
            moved(Location); timer.Start();
        };
        MouseDown+=drag;
        Action<string,int,int,float,Color> line=(text,y,h,size,color)=>{
            var label=new Label{Text=text,Left=18,Top=y,Width=390,Height=h,ForeColor=color,
                Font=new Font("맑은 고딕",size,FontStyle.Bold),AutoEllipsis=true};
            label.MouseDown+=drag;Controls.Add(label);
        };
        line((preview?"[테스트]  ":"")+quote.Contract+"    "+quote.Model+"    "+DateTime.Now.ToString("HH:mm:ss"),12,24,10,accent);
        line(condition,40,55,13,Color.White);
        line(History.Tick(quote.Basis)+"틱     시장 "+quote.Price.ToString("0.00")+"    이론 "+quote.Fair.ToString("0.0000"),97,26,11,accent);
        line("수렴 예상손익   "+quote.Profit,125,27,11,Color.White);
        line("드래그하여 위치 저장    ·    × 닫기",160,22,9,Color.LightSteelBlue);
        var close=new Button{Text="×",Bounds=new Rectangle(391,3,37,32),FlatStyle=FlatStyle.Flat,ForeColor=Color.White,Font=new Font("Segoe UI",14)};
        close.FlatAppearance.BorderSize=0;
        close.Click+=delegate{Close();};Controls.Add(close);close.BringToFront();
        timer.Interval=1000*(preview?Math.Max(20,options.Duration):options.Duration);
        timer.Tick+=delegate{Close();};
        Shown+=delegate{
            timer.Start();
            if(options.Sound==1)SystemSounds.Asterisk.Play();
            if(options.Sound==2)SystemSounds.Exclamation.Play();
        };
    }
 }
}
