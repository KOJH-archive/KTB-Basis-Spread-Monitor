using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Globalization;
using System.Linq;
using System.Windows.Forms;
using System.IO;

namespace KtbAlerts {
 public static class ObservationSeries {
    public static bool Connect(Observation previous,Observation current) {
        if(previous==null || current==null || !previous.IsValid || !current.IsValid)return false;
        double seconds=(current.TimeUtc-previous.TimeUtc).TotalSeconds;
        return previous.SessionId==current.SessionId && previous.SourceId==current.SourceId &&
            previous.Contract==current.Contract && seconds>=0 && seconds<=5;
    }
 }
 sealed class IntradayChart:Form {
    readonly DateTimePicker date=new DateTimePicker{Format=DateTimePickerFormat.Custom,CustomFormat="yyyy-MM-dd",Width=130};
    readonly ComboBox source=new ComboBox{DropDownStyle=ComboBoxStyle.DropDownList,Width=285};
    readonly ComboBox period=new ComboBox{DropDownStyle=ComboBoxStyle.DropDownList,Width=112};
    readonly Label summary=new Label{Dock=DockStyle.Top,Height=56,Padding=new Padding(18,5,0,0)};
    readonly Label details=new Label{Dock=DockStyle.Bottom,Height=44,Padding=new Padding(18,5,0,0)};
    readonly CarryPlot plot=new CarryPlot{Dock=DockStyle.Fill};
    readonly ObservationJournal journal;
    readonly Func<List<Observation>> memory;
    readonly List<Observation> samples=new List<Observation>();
    readonly HashSet<string> ids=new HashSet<string>();
    List<string> keys=new List<string>();
    bool loading;
    int skipped;
    public IntradayChart(ObservationJournal journal,Func<List<Observation>> memory) {
        this.journal=journal;this.memory=memory;
        Text="KTB | 캐리와 잔여 괴리 장중 차트 · KST";
        Font=new Font("맑은 고딕",10);BackColor=Color.FromArgb(245,248,251);
        StartPosition=FormStartPosition.CenterScreen;MinimumSize=new Size(850,540);Size=new Size(1120,720);
        var tools=new FlowLayoutPanel{Dock=DockStyle.Top,Height=48,Padding=new Padding(14,9,0,0),WrapContents=false};
        tools.Controls.Add(date);tools.Controls.Add(source);
        period.Items.AddRange(new[]{"전체","최근 60분","최근 15분"});period.SelectedIndex=0;
        tools.Controls.Add(period);
        var reload=new Button{Text="다시 읽기",AutoSize=true};
        reload.Click+=delegate{LoadDay();};tools.Controls.Add(reload);
        var export=new Button{Text="구간 CSV 내보내기",AutoSize=true};
        export.Click+=delegate{Export();};tools.Controls.Add(export);
        Controls.Add(plot);Controls.Add(summary);Controls.Add(tools);Controls.Add(details);
        date.Value=DateTime.UtcNow.AddHours(9).Date;
        date.ValueChanged+=delegate{LoadDay();};
        source.SelectedIndexChanged+=delegate{if(!loading)RefreshPlot();};
        period.SelectedIndexChanged+=delegate{RefreshPlot();};
        plot.HoverSample=ShowSample;
        Shown+=delegate{LoadDay();};
    }
    void Insert(Observation sample) {
        if(sample.KoreaTime.Date!=date.Value.Date || !ids.Add(sample.Id))return;
        samples.Add(sample);
    }
    void LoadDay() {
        loading=true;
        samples.Clear();ids.Clear();skipped=0;
        string error=null;
        try{
            foreach(var sample in journal.Load(date.Value.Date,out skipped))Insert(sample);
        }catch(Exception ex){error="파일 읽기 오류 · "+ex.Message;}
        foreach(var sample in memory())Insert(sample);
        samples.Sort((a,b)=>a.TimeUtc.CompareTo(b.TimeUtc));
        RebuildSources();
        loading=false;
        RefreshPlot();
        if(error!=null)details.Text=error;
    }
    void RebuildSources() {
        string selected=source.SelectedIndex>=0 && source.SelectedIndex<keys.Count?keys[source.SelectedIndex]:null;
        if(selected==null || selected.EndsWith("|",StringComparison.Ordinal)){
            var latest=samples.LastOrDefault(s=>s.Contract!="");
            if(latest!=null)selected=latest.SourceId+"|"+latest.Contract;
        }
        keys=samples.Select(s=>s.SourceId+"|"+s.Contract).Distinct().OrderBy(k=>k).ToList();
        source.Items.Clear();
        foreach(var key in keys) {
            var parts=key.Split('|');
            source.Items.Add((parts[1]==""?"종목 미수신":parts[1])+"   ["+parts[0]+"]");
        }
        if(keys.Count>0)source.SelectedIndex=Math.Max(0,keys.IndexOf(selected));
    }
    public void Add(Observation sample) {
        if(sample.KoreaTime.Date!=date.Value.Date)return;
        loading=true;
        Insert(sample);
        string key=sample.SourceId+"|"+sample.Contract;
        if(!keys.Contains(key))RebuildSources();
        loading=false;
        RefreshPlot();
    }
    List<Observation> VisibleSamples() {
        if(source.SelectedIndex<0 || source.SelectedIndex>=keys.Count)return new List<Observation>();
        string key=keys[source.SelectedIndex];
        var rows=samples.Where(s=>s.SourceId+"|"+s.Contract==key).OrderBy(s=>s.TimeUtc).ToList();
        if(rows.Count==0)return rows;
        double minutes=period.SelectedIndex==1?60:period.SelectedIndex==2?15:0;
        if(minutes>0){
            var from=rows[rows.Count-1].TimeUtc.AddMinutes(-minutes);
            rows=rows.Where(s=>s.TimeUtc>=from).ToList();
        }
        return rows;
    }
    void RefreshPlot() {
        var rows=VisibleSamples();
        plot.Samples=rows;
        plot.Invalidate();
        var good=rows.Where(s=>s.IsValid).ToList();
        if(good.Count==0)summary.Text="정상 캐리 관측 대기 · 날짜, 종목과 Excel 수신 상태를 확인하세요.";
        else summary.Text=String.Format(CultureInfo.InvariantCulture,
            "정상 {0:N0}개 / 전체 {1:N0}행   |   캐리 관측 평균 {2:F2}틱   범위 {3:F2}~{4:F2}\r\n잔여 관측 평균 {5:F2}틱   범위 {6:F2}~{7:F2}   |   마지막 관측 {8:HH:mm:ss} KST",
            good.Count,rows.Count,good.Average(s=>s.Carry.Value),good.Min(s=>s.Carry.Value),good.Max(s=>s.Carry.Value),
            good.Average(s=>s.Residual.Value),good.Min(s=>s.Residual.Value),good.Max(s=>s.Residual.Value),
            rows[rows.Count-1].KoreaTime);
        details.Text="날짜별 저장 기록과 현재 감시 관측을 표시합니다. 각 그래프의 세로축은 별도입니다. 마우스를 올려 상세 값을 확인하세요."+
            (skipped>0?"   읽기 제외 "+skipped+"행":"");
    }
    void ShowSample(Observation sample) {
        if(sample==null){details.Text="해당 시각의 관측이 없습니다. 공백 구간입니다.";return;}
        details.Text=sample.KoreaTime.ToString("HH:mm:ss.fff")+" KST   "+sample.Quality+"   "+sample.Reason+
            (sample.IsValid?"\r\n캐리 "+History.Tick(sample.Carry.Value)+"틱   잔여 "+History.Tick(sample.Residual.Value)+
            "틱   시장 "+sample.Market+"   RP "+sample.Repo+"%   "+sample.Direction+" "+sample.Contracts+"계약":"");
    }
    void Export() {
        var rows=VisibleSamples();
        if(rows.Count==0){MessageBox.Show("내보낼 관측이 없습니다.");return;}
        using(var picker=new SaveFileDialog{Filter="CSV|*.csv",FileName="KTB_"+date.Value.ToString("yyyyMMdd")+"_observations.csv"}){
            if(picker.ShowDialog()!=DialogResult.OK)return;
            try{
                if(journal.IsArchivePath(picker.FileName))
                    throw new IOException("원본 기록 파일과 다른 위치를 선택하세요.");
                ObservationJournal.Export(picker.FileName,rows);
                details.Text="CSV 내보내기 완료 · "+rows.Count+"행";
            }catch(Exception ex){MessageBox.Show("내보내기 실패 · "+ex.Message);}
        }
    }
 }
 sealed class CarryPlot:Panel {
    public List<Observation> Samples=new List<Observation>();
    public Action<Observation> HoverSample;
    int mouse=-1;
    public CarryPlot(){DoubleBuffered=true;BackColor=Color.White;}
    protected override void OnMouseMove(MouseEventArgs e) {
        base.OnMouseMove(e);mouse=e.X;
        if(Samples.Count>0 && HoverSample!=null){
            var from=Samples[0].TimeUtc;double span=Math.Max(1,(Samples[Samples.Count-1].TimeUtc-from).TotalSeconds);
            double fraction=Math.Max(0,Math.Min(1,(e.X-80.0)/Math.Max(1,Width-110)));
            var target=from.AddSeconds(span*fraction);
            int lo=0,hi=Samples.Count-1;
            while(lo<hi){int mid=(lo+hi)/2;if(Samples[mid].TimeUtc<target)lo=mid+1;else hi=mid;}
            if(lo>0 && Math.Abs((Samples[lo-1].TimeUtc-target).TotalSeconds)<Math.Abs((Samples[lo].TimeUtc-target).TotalSeconds))lo--;
            HoverSample(Math.Abs((Samples[lo].TimeUtc-target).TotalSeconds)<=5?Samples[lo]:null);
        }
        Invalidate();
    }
    protected override void OnMouseLeave(EventArgs e){mouse=-1;Invalidate();base.OnMouseLeave(e);}
    protected override void OnPaint(PaintEventArgs e) {
        base.OnPaint(e);
        if(Width<200 || Height<180)return;
        e.Graphics.SmoothingMode=SmoothingMode.None;
        int height=(Height-112)/2;
        Draw(e.Graphics,new Rectangle(80,30,Width-110,height),"캐리 효과 (틱)",true,Color.FromArgb(0,112,111));
        Draw(e.Graphics,new Rectangle(80,height+86,Width-110,height),"잔여 고평·저평 (틱)",false,Color.FromArgb(205,104,35));
    }
    void Draw(Graphics g,Rectangle area,string title,bool carry,Color color) {
        using(var brush=new SolidBrush(Color.FromArgb(21,43,66)))g.DrawString(title,Font,brush,area.Left,area.Top-23);
        var good=Samples.Where(s=>s.IsValid).ToList();
        double low=good.Count==0?-1:Math.Min(0,good.Min(s=>carry?s.Carry.Value:s.Residual.Value));
        double high=good.Count==0?1:Math.Max(0,good.Max(s=>carry?s.Carry.Value:s.Residual.Value));
        double padding=Math.Max(0.5,(high-low)*0.08);
        low-=padding;high+=padding;
        using(var grid=new Pen(Color.FromArgb(226,232,237)))
        using(var brush=new SolidBrush(Color.DimGray)){
            for(int i=0;i<=4;i++){
                float y=area.Top+area.Height*i/4f;
                g.DrawLine(grid,area.Left,y,area.Right,y);
                g.DrawString((high-(high-low)*i/4).ToString("0.00"),Font,brush,2,y-8);
            }
        }
        if(Samples.Count==0)return;
        var from=Samples[0].TimeUtc;double span=Math.Max(1,(Samples[Samples.Count-1].TimeUtc-from).TotalSeconds);
        using(var brush=new SolidBrush(Color.DimGray)){
            for(int i=0;i<=4;i++){
                float x=area.Left+area.Width*i/4f;
                g.DrawString(from.AddSeconds(span*i/4).ToOffset(TimeSpan.FromHours(9)).ToString("HH:mm:ss"),Font,brush,x-28,area.Bottom+4);
            }
        }
        var oldClip=g.Clip;
        g.SetClip(area);
        using(var pen=new Pen(color,1.5f)){
            Observation previous=null;
            int lastX=0;float lastY=0,minY=0,maxY=0;
            foreach(var sample in Samples){
                if(!sample.IsValid){
                    if(previous!=null)g.DrawLine(pen,lastX,minY,lastX,maxY);
                    previous=null;continue;
                }
                int x=area.Left+(int)((sample.TimeUtc-from).TotalSeconds/span*area.Width);
                float y=area.Bottom-(float)(((carry?sample.Carry.Value:sample.Residual.Value)-low)/(high-low)*area.Height);
                bool connect=ObservationSeries.Connect(previous,sample);
                if(previous!=null && (x!=lastX || !connect))g.DrawLine(pen,lastX,minY,lastX,maxY);
                if(connect && x!=lastX)g.DrawLine(pen,lastX,lastY,x,y);
                if(previous==null || x!=lastX || !connect){minY=y;maxY=y;}
                else{minY=Math.Min(minY,y);maxY=Math.Max(maxY,y);}
                if(!connect)g.DrawRectangle(pen,x,y,1,1);
                previous=sample;lastX=x;lastY=y;
            }
            if(previous!=null)g.DrawLine(pen,lastX,minY,lastX,maxY);
        }
        if(mouse>=area.Left && mouse<=area.Right){
            using(var cursor=new Pen(Color.SlateGray){DashStyle=DashStyle.Dash})g.DrawLine(cursor,mouse,area.Top,mouse,area.Bottom);
        }
        g.Clip=oldClip;
        oldClip.Dispose();
    }
 }
}
