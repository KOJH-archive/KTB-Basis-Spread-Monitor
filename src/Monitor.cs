using System;
using System.Drawing;
using System.Windows.Forms;
using System.IO;
using System.Threading;
using System.Globalization;
using System.Diagnostics;

namespace KtbAlerts {
 sealed class MonitorWindow:Form {
    readonly Color ink=Color.FromArgb(21,43,66), teal=Color.FromArgb(0,112,111);
    readonly CheckBox[] flags=new CheckBox[4];
    readonly NumericUpDown[] thresholds=new NumericUpDown[4];
    readonly Options options=Storage.Load<Options>("settings.xml");
    readonly History history=Storage.Load<History>("session.xml");
    readonly System.Windows.Forms.Timer watch=new System.Windows.Forms.Timer{Interval=1000};
    Label status,quoteText,rangeText,location;
    ComboBox sound,metric,basisChoice;
    CheckBox session;
    CheckBox recording;
    TextBox start,end,path;
    NumericUpDown cooldown,duration,stale;
    ListBox events;
    Button toggle;
    Toast toast;
    ExcelFeed feed;
    int generation;
    DateTime received,changed;
    Quote previous;
    readonly ObservationJournal journal=new ObservationJournal(Path.Combine(Storage.Folder,"observations"));
    readonly System.Collections.Generic.List<Observation> live=new System.Collections.Generic.List<Observation>();
    ObservationQuality observationQuality=new ObservationQuality();
    Observation lastObservation;
    string recordingSession,lastContract="",sourceId="",recordingFailure;
    long sequence;
    Label recordingStatus;
    IntradayChart chart;
    bool running;
    static DateTime Now {get{return DateTime.UtcNow.AddHours(9);}}
    T Place<T>(T item,int x,int y,int w,int h) where T:Control {
        item.SetBounds(x,y,w,h);
        Controls.Add(item);return item;
    }
    Label Caption(string text,int x,int y,int width,int size=10,bool bold=false){
        return Place(new Label{Text=text,AutoEllipsis=true,TextAlign=ContentAlignment.MiddleLeft,
            Font=new Font("맑은 고딕",size,bold?FontStyle.Bold:FontStyle.Regular)},x,y,width,30);
    }
    Button ActionButton(string text,int x,int y,int w,Action action){
        var b=Place(new Button{Text=text,BackColor=teal,ForeColor=Color.White,FlatStyle=FlatStyle.Flat,Cursor=Cursors.Hand},x,y,w,33);
        b.FlatAppearance.BorderSize=0;
        b.Click+=delegate{action();};return b;
    }
    NumericUpDown Number(int x,int y,decimal min,decimal max,decimal value,int digits){
        return Place(new NumericUpDown{Minimum=min,Maximum=max,Value=value,DecimalPlaces=digits,
            Increment=digits==0?1:0.5M,TextAlign=HorizontalAlignment.Right},x,y,82,28);
    }
    ComboBox Choice(int x,int y,int w,string[] names,int index){
        var combo=Place(new ComboBox{DropDownStyle=ComboBoxStyle.DropDownList},x,y,w,29);
        combo.Items.AddRange(names);combo.SelectedIndex=index;return combo;
    }
    public MonitorWindow(){
        Text="KTB  |  3선 차익거래 알림";
        Font=new Font("맑은 고딕",10);
        ForeColor=ink;BackColor=Color.FromArgb(245,248,251);
        FormBorderStyle=FormBorderStyle.FixedSingle;MaximizeBox=false;
        StartPosition=FormStartPosition.CenterScreen;
        AutoScroll=true;
        ClientSize=new Size(744,Math.Min(694,Screen.PrimaryScreen.WorkingArea.Height-50));
        Caption("3선 차익거래 알림",22,12,340,16,true);
        toggle=ActionButton("감시 시작",594,12,124,Toggle);
        path=Place(new TextBox{Text=options.FileName,ReadOnly=true,BackColor=Color.White},24,57,580,30);
        ActionButton("파일 선택",612,53,106,Browse);
        status=Caption("Excel에서 위 파일을 열고 감시 시작을 누르세요.",24,90,695,10,true);
        quoteText=Caption("시장가  —      이론가  —      괴리  —",24,123,695,13,true);
        quoteText.ForeColor=teal;
        rangeText=Caption("고저점은 오늘 감시 중 수집한 값으로 계산합니다.",24,155,695);
        basisChoice=Choice(24,197,335,new[]{"알림 기준    |    대시보드 선택 괴리","알림 기준    |    RP 잔여 괴리"},options.ResidualMode?1:0);
        metric=Choice(383,197,335,new[]{"장중 변동 기준    |    고평·저평 괴리","장중 변동 기준    |    선물 시장가"},options.PriceMode?1:0);
        var names=new[]{"고평 이상 (+)","저평 이하 (−)","당일 저점 대비 상승","당일 고점 대비 하락"};
        for(int i=0;i<4;i++){
            int x=i<2?24:383,y=237+36*(i%2);
            flags[i]=Place(new CheckBox{Text=names[i],Checked=options.Enabled[i]},x,y,208,28);
            thresholds[i]=Number(x+222,y,i==1?-9999M:0.01M,i==1?-0.01M:9999M,(decimal)options.Thresholds[i],2);
        }
        session=Place(new CheckBox{Text="시간 제한 (한국)",Checked=options.SessionOnly},24,319,154,29);
        start=Place(new TextBox{Text=options.Start},181,320,69,28);
        Caption("~",255,318,24);
        end=Place(new TextBox{Text=options.End},278,320,69,28);
        Caption("재알림 대기 (초)",383,317,205);
        cooldown=Number(605,320,0,86400,options.Cooldown,0);
        Caption("시세 무변동 보류 (초)",24,356,214);
        stale=Number(246,358,5,7200,options.Stale,0);
        Caption("팝업 표시 (초)",383,356,200);
        duration=Number(605,358,3,120,options.Duration,0);
        sound=Choice(24,403,167,new[]{"소리 끔","알림음 1","알림음 2"},options.Sound);
        ActionButton("팝업 시험 / 위치 지정",201,401,181,Preview);
        ActionButton("오른쪽 하단",391,401,123,delegate{options.Left=int.MinValue;Preview();});
        ActionButton("설정 저장 및 적용",528,401,190,Save);
        location=Caption("",24,440,694);
        PositionText();
        recording=Place(new CheckBox{Text="관측 CSV 저장",Checked=options.RecordObservations},24,482,150,30);
        recordingStatus=Caption("감시 시작 후 저장",177,482,200,9);
        ActionButton("장중 차트 / 기록",383,480,176,OpenChart);
        ActionButton("기록 폴더",594,480,124,OpenFolder);
        events=Place(new ListBox{HorizontalScrollbar=true,IntegralHeight=false,BorderStyle=BorderStyle.FixedSingle},24,522,694,123);
        Caption("조건을 벗어났다가 다시 충족하면 대기시간 후 알립니다. 최소화해도 감시는 계속됩니다.",24,652,697,9);
        watch.Tick+=delegate{
            if(running && (DateTime.UtcNow-received).TotalSeconds>7) {
                State("Excel 응답 지연 · 알림 보류",true);
                var sample=Observation.Unavailable("Excel 수신 7초 초과");
                sample.Quality="TIMEOUT";RecordObservation(sample);
            }
        };
        watch.Start();
        FormClosing+=delegate{Stop();journal.Dispose();if(chart!=null)chart.Close();if(toast!=null)toast.Close();};
    }
    void PositionText(){
        location.Text="팝업 위치   "+(options.Left==int.MinValue?"기본 화면 오른쪽 하단":options.Left+", "+options.Top)+"     |     시험 팝업을 원하는 화면으로 끌어 놓으세요.";
    }
    void OpenFolder(){
        Directory.CreateDirectory(Storage.Folder);
        Process.Start("explorer.exe",Storage.Folder);
    }
    void OpenChart(){
        if(chart==null || chart.IsDisposed)
            chart=new IntradayChart(journal,delegate{return new System.Collections.Generic.List<Observation>(live);});
        chart.Show();chart.Activate();
    }
    void RecordObservation(Observation sample){
        sample.SessionId=recordingSession;sample.Id=recordingSession+"-"+(++sequence);
        sample.SourceId=sourceId;
        sample.AlertModel=options.ResidualMode?"RP 잔여":"대시보드";
        if(System.Text.RegularExpressions.Regex.IsMatch(sample.Contract,@"^KTB3F\d{4}$"))lastContract=sample.Contract;
        else sample.Contract=lastContract;
        observationQuality.Apply(sample,options);
        if(!ObservationJournal.Retain(lastObservation,sample))return;
        lastObservation=sample;
        if(live.Count>0 && live[live.Count-1].KoreaTime.Date!=sample.KoreaTime.Date)live.Clear();
        live.Add(sample);
        if(live.Count>100000)live.RemoveRange(0,live.Count-100000);
        if(chart!=null && !chart.IsDisposed)chart.Add(sample);
        if(!options.RecordObservations){recordingStatus.Text="CSV 꺼짐 · 차트만 관측";return;}
        try{
            journal.Append(sample);
            recordingStatus.Text="CSV "+sample.KoreaTime.ToString("HH:mm:ss")+" · "+(sample.IsValid?"정상":"상태");
            recordingStatus.ForeColor=ink;
            if(recordingFailure!=null){Note("관측 CSV 저장 복구");recordingFailure=null;}
        }catch(IOException ex){RecordingError(ex);}
         catch(UnauthorizedAccessException ex){RecordingError(ex);}
    }
    void RecordingError(Exception error){
        try{journal.Dispose();}catch(IOException){}recordingStatus.Text="CSV 저장 실패";
        recordingStatus.ForeColor=Color.Maroon;
        if(recordingFailure!=error.Message){recordingFailure=error.Message;Note("관측 CSV 저장 실패 · "+error.Message);}
    }
    void Browse(){
        using(var picker=new OpenFileDialog{Filter="Excel|*.xlsx;*.xlsm",FileName=path.Text}){
            if(picker.ShowDialog()!=DialogResult.OK)return;
            Stop();path.Text=picker.FileName;
        }
    }
    void State(string text,bool warning){
        status.ForeColor=warning?Color.Maroon:ink;status.Text=text;
        if(warning){quoteText.Text="수신 확인 전 · 알림 보류";rangeText.Text="고저점 갱신 대기";}
    }
    void Note(string text){
        events.Items.Insert(0,Now.ToString("HH:mm:ss")+"   "+text);
        if(events.Items.Count>150)events.Items.RemoveAt(150);
    }
    void Persist(){
        try{Storage.Save("settings.xml",options);}
        catch(Exception e){MessageBox.Show("설정 저장 실패  "+e.Message);}
    }
    bool Apply(){
        TimeSpan a,b;
        if(!TimeSpan.TryParseExact(start.Text,@"hh\:mm",CultureInfo.InvariantCulture,out a) ||
           !TimeSpan.TryParseExact(end.Text,@"hh\:mm",CultureInfo.InvariantCulture,out b)){
            MessageBox.Show("시간은 08:45처럼 입력하세요.");return false;
        }
        for(int i=0;i<4;i++){
            options.Enabled[i]=flags[i].Checked;
            options.Thresholds[i]=(double)thresholds[i].Value;
        }
        options.Start=start.Text;options.End=end.Text;options.SessionOnly=session.Checked;
        options.FileName=path.Text;options.Sound=sound.SelectedIndex;
        options.Cooldown=(int)cooldown.Value;options.Stale=(int)stale.Value;
        options.Duration=(int)duration.Value;options.PriceMode=metric.SelectedIndex==1;
        options.ResidualMode=basisChoice.SelectedIndex==1;
        options.RecordObservations=recording.Checked;
        if(!options.RecordObservations)journal.Dispose();
        Persist();return true;
    }
    void Save(){if(Apply())Note("설정을 적용했습니다.");}
    void Popup(Quote q,string reason,bool test){
        if(toast!=null && !toast.IsDisposed)toast.Close();
        toast=new Toast(options,reason,q,test,delegate(Point p){
            options.Left=p.X;options.Top=p.Y;Persist();PositionText();
        });
        toast.Show();
    }
    void Preview(){
        options.Sound=sound.SelectedIndex;options.Duration=(int)duration.Value;
        PositionText();
        Popup(new Quote{Contract="3선 예시",Model="단말기",Price=104.18,Fair=104.09,Basis=9,Profit="예시"},"이 팝업을 끌어 위치를 지정하세요",true);
    }
    void Stop(){
        if(running){
            var sample=Observation.Unavailable("사용자 감시 중지");
            sample.Quality="STOPPED";RecordObservation(sample);
        }
        journal.Dispose();
        if(feed!=null)feed.Stop();
        generation++;running=false;toggle.Text="감시 시작";
        State("감시 중지",false);quoteText.Text="—";rangeText.Text="";
    }
    void Toggle(){
        if(running){Stop();return;}
        if(!Apply())return;
        if(!File.Exists(path.Text)){State("파일 선택에서 최종 통합문서를 지정하세요.",true);return;}
        int token=++generation;
        recordingSession=Guid.NewGuid().ToString("N");sequence=0;lastObservation=null;
        sourceId=Observation.IdentifySource(path.Text);lastContract="";
        observationQuality=new ObservationQuality();
        previous=null;received=DateTime.UtcNow;running=true;toggle.Text="감시 중지";
        State("Excel 연결 중",false);
        feed=new ExcelFeed(path.Text,delegate(FeedFrame frame){
            var stamp=DateTime.UtcNow;
            try{BeginInvoke(new Action(delegate{
                if(token!=generation || (DateTime.UtcNow-stamp).TotalSeconds>3)return;
                received=stamp;
                try{RecordObservation(frame.Sample);ProcessQuote(frame.Quote,frame.Error);}catch(Exception e){Stop();State("감시 중지 · "+e.Message,true);}
            }));}catch(InvalidOperationException){}
        },delegate{return options.ResidualMode;});
    }
    void ProcessQuote(Quote q,string error){
        if(error!=null){State(error,true);return;}
        if(options.ResidualMode!=(q.Model=="RP 잔여"))return;
        var now=Now;
        if(previous==null || previous.Price!=q.Price || previous.Fair!=q.Fair ||
           previous.Model!=q.Model || previous.Contract!=q.Contract)changed=now;
        previous=q;
        if(!options.InSession(now)){State("설정 시간 외 · "+now.ToString("HH:mm:ss")+" KST",true);return;}
        if((now-changed).TotalSeconds>=options.Stale){State("시장가와 이론가 무변동 · 다음 변동까지 보류",true);return;}
        var hits=history.Update(q,options,now);
        var s=history.Current;
        if(history.Changed)Storage.Save("session.xml",history);
        State("감시 중    "+q.Contract+"    "+q.Model+"    "+now.ToString("HH:mm:ss")+" KST    |    수렴 손익 "+q.Profit,false);
        quoteText.Text="시장 "+q.Price.ToString("0.00")+"      이론 "+q.Fair.ToString("0.0000")+"      괴리 "+History.Tick(q.Basis)+"틱";
        string low=options.PriceMode?(s.Low/100).ToString("0.00"):History.Tick(s.Low)+"틱";
        string high=options.PriceMode?(s.High/100).ToString("0.00"):History.Tick(s.High)+"틱";
        rangeText.Text=s.First.ToString("HH:mm:ss")+"부터 관측    "+(options.PriceMode?"선물":"괴리")+" 저점 "+low+"     고점 "+high;
        if(hits.Count==0)return;
        var reason=String.Join(" / ",hits);
        Popup(q,reason,false);
        string entry=q.Contract+"  "+q.Model+"  "+History.Tick(q.Basis)+"틱   "+reason+"   "+q.Profit;
        Note(entry);
        File.AppendAllText(Path.Combine(Storage.Folder,now.ToString("yyyyMMdd")+".log"),now.ToString("HH:mm:ss")+"  "+entry+"  시장 "+q.Price+" 이론 "+q.Fair+"  저점 "+low+" 고점 "+high+Environment.NewLine);
    }
    [STAThread] static void Main(string[] args){
        Application.EnableVisualStyles();
        using(var gate=new Mutex(false,@"Local\KtbBasisAlertMonitor_v1")){
            try{
                if(!gate.WaitOne(0)){MessageBox.Show("이미 알림 창이 실행 중입니다.");return;}
            }catch(AbandonedMutexException){}
            try{Application.Run(new MonitorWindow());}
            catch(Exception e){MessageBox.Show(e.GetBaseException().Message,"KTB 알림");}
        }
    }
 }
}
