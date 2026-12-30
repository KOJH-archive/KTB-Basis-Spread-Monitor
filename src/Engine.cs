using System;
using System.Collections.Generic;
using System.IO;
using System.Xml.Serialization;

namespace KtbAlerts {
 public class Options {
    public string FileName = Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "..", "templates", "KTB_Example.xlsx"));
    public double[] Thresholds = { 10, -10, 5, 5 };
    public bool[] Enabled = { true, true, true, true };
    public int Cooldown = 60, Duration = 10, Sound = 0, Left = int.MinValue, Top, Stale = 120;
    public bool PriceMode, ResidualMode, RecordObservations = true, SessionOnly = true;
    public string Start = "08:45", End = "15:45";

    public bool InSession(DateTime now) {
        if (!SessionOnly) return true;
        var t = now.TimeOfDay;
        var start = TimeSpan.Parse(Start);
        var end = TimeSpan.Parse(End).Add(TimeSpan.FromMinutes(1));
        return start < end ? t >= start && t < end : t >= start || t < end;
    }
 }
 public static class Storage {
    public static readonly string Folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"KtbBasisAlerts");
    public static T Load<T>(string name) where T:new() {
        string path = Path.Combine(Folder,name);
        if (!File.Exists(path)) return new T();
        using(var stream = File.OpenRead(path)) return (T)new XmlSerializer(typeof(T)).Deserialize(stream);
    }
    public static void Save<T>(string name,T value) {
        Directory.CreateDirectory(Folder);
        string path=Path.Combine(Folder,name);
        using(var stream=File.Create(path+".new")) new XmlSerializer(typeof(T)).Serialize(stream,value);
        if(File.Exists(path)) File.Replace(path+".new",path,null);
        else File.Move(path+".new",path);
    }
 }
 public class Quote {
    public double Price, Fair, Basis;
    public string Contract, Model, Profit;
    public static Quote Read(object[,] data, bool residual = false) {
        // Dashboard!C12:L35, Excel SAFEARRAY is one based.
        string contract=Convert.ToString(data[4,1]);
        string model=Convert.ToString(data[5,1]);
        if(Convert.ToString(data[1,5])!="정상" || !System.Text.RegularExpressions.Regex.IsMatch(contract,@"^KTB3F\d{4}$"))
            throw new Exception("근월물 확인 필요 · Dashboard G12");
        if(residual) return ReadResidual(data, contract);
        if(model!="단말기" && model!="RP 자체") throw new Exception("이론가 선택 확인 · C16");
        if(!(data[4,3] is double) || !(data[4,4] is double) || !(data[4,5] is double))
            throw new Exception("시세 대기 · E15 / F15 / G15");
        var q=new Quote {Contract=contract,Model=model,Fair=(double)data[4,3],Price=(double)data[4,4],Basis=(double)data[4,5],
            Profit=data[5,8] is double ? ((double)data[5,8]).ToString("+#,##0;-#,##0;0")+"원" : "확인 필요"};
        if(!(q.Price>0 && q.Fair>0 && Math.Abs((q.Price-q.Fair)*100-q.Basis)<0.00001))
            throw new Exception("시장가와 이론가 재계산 대기");
        object selected=data[5,model=="단말기"?3:5];
        if(!(selected is double) || Math.Abs((double)selected-q.Fair)>0.000001)
            throw new Exception("선택한 이론가 재계산 대기");
        return q;
    }
    static Quote ReadResidual(object[,] data,string contract) {
        if(data.GetLength(0)<24 || data.GetLength(1)<8 ||
           !(data[4,4] is double) || !(data[21,1] is double) ||
           !(data[21,4] is double) || !(data[21,6] is double) ||
           !(data[21,8] is double) || !(data[24,1] is double))
            throw new Exception("잔여 괴리 대기 · v0.2.0 템플릿 C32:J35 확인");
        double price=(double)data[4,4],spot=(double)data[21,1],
            carry=(double)data[21,4],fair=(double)data[21,6],
            basis=(double)data[21,8],total=(double)data[24,1];
        if(!(price>0 && spot>0 && fair>0 &&
             Math.Abs((price-fair)*100-basis)<0.00001 &&
             Math.Abs((fair-spot)*100-carry)<0.00001 &&
             Math.Abs((price-spot)*100-total)<0.00001 &&
             Math.Abs(total-carry-basis)<0.00001))
            throw new Exception("캐리 분해 재계산 대기");
        return new Quote {Contract=contract,Model="RP 잔여",Price=price,Fair=fair,Basis=basis,
            Profit=data[24,8] is double ? ((double)data[24,8]).ToString("+#,##0;-#,##0;0")+"원" : "확인 필요"};
    }
 }
 public class Session {
    public string Key, Rules;
    public double Low, High;
    public DateTime First;
    public bool[] Fired = new bool[4];
    public DateTime[] Last = new DateTime[4];
 }
 public class History {
    public List<Session> Sessions=new List<Session>();
    [XmlIgnore] public Session Current {get;private set;}
    [XmlIgnore] public bool Changed {get;private set;}
    public static string Tick(double x) {return x.ToString("+0.00;-0.00;0.00");}
    public List<string> Update(Quote q,Options opt,DateTime now) {
        Changed=false;
        string date=now.ToString("yyyyMMdd");
        string key=date+"|"+opt.FileName+"|"+q.Contract+"|"+(opt.PriceMode?"시장가":q.Model)+"|"+(opt.SessionOnly?opt.Start+opt.End:"전체");
        double value=opt.PriceMode?Math.Round(q.Price*100,6):q.Basis;
        Sessions.RemoveAll(s=>!s.Key.StartsWith(date+"|"));
        Current=Sessions.Find(s=>s.Key==key);
        if(Current==null) {
            Current=new Session{Key=key,Low=value,High=value,First=now};
            Sessions.Add(Current);
            Changed=true;
        }
        var s0=Current;
        string rules=String.Join("/",opt.Thresholds)+String.Join("/",opt.Enabled)+q.Model;
        if(s0.Rules!=rules) {
            s0.Rules=rules;
            s0.Fired=new bool[4];
            s0.Last=new DateTime[4];
            Changed=true;
        }
        if(value<s0.Low) {s0.Low=value; Changed=true;}
        if(value>s0.High) {s0.High=value; Changed=true;}
        double up=Math.Round(value-s0.Low,8),down=Math.Round(s0.High-value,8);
        var t=opt.Thresholds;
        double[] excess={q.Basis-t[0],t[1]-q.Basis,up-t[2],down-t[3]};
        string metric=opt.PriceMode?"선물":"괴리";
        string[] messages={"고평 "+Tick(t[0])+"틱 이상","저평 "+Tick(t[1])+"틱 이하",
            metric+" 저점 대비 "+up.ToString("0.##")+"틱 상승",metric+" 고점 대비 "+down.ToString("0.##")+"틱 하락"};
        var hits=new List<string>();
        for(int i=0;i<4;i++) {
            if(!opt.Enabled[i]) continue;
            if(excess[i]<0 && s0.Fired[i]) {s0.Fired[i]=false; Changed=true;}
            if(excess[i]>=0 && !s0.Fired[i] && (now-s0.Last[i]).TotalSeconds>=opt.Cooldown) {
                s0.Last[i]=now;
                s0.Fired[i]=true;
                Changed=true;
                hits.Add(messages[i]);
            }
        }
        return hits;
    }
 }
}
