using System;
using System.IO;
using System.Collections.Generic;
using System.Text;
using KtbAlerts;

static class ObservationTests {
    static void Check(bool valid,string name){
        if(!valid)throw new Exception(name);
        Console.WriteLine("PASS "+name);
    }
    public static Observation Sample(DateTimeOffset time,string id) {
        return new Observation {TimeUtc=time,Id=id,SessionId="test-session",SourceId="example",
            Contract="KTB3F2703",SelectedModel="단말기",AlertModel="RP 잔여",Quality="VALID",
            Market=104.20,SelectedFair=104.05,SelectedBasis=15,Spot=104.10,Carry=6,RpFair=104.16,Residual=4,Total=10,
            Repo=3.35,Contracts=20,Direction="매도",SelectedPnl=3000000,ResidualPnl=800000};
    }
    public static void Run(){
        var time=new DateTimeOffset(2026,12,30,0,0,0,TimeSpan.Zero);
        var full=(object[,])Array.CreateInstance(typeof(object),new[]{32,10},new[]{1,1});
        full[9,5]="정상";full[12,1]="KTB3F2703";full[13,1]="단말기";
        full[12,3]=104.05;full[12,4]=104.20;full[12,5]=15.0;full[13,3]=104.05;
        full[13,8]=3000000.0;full[12,7]=20.0;full[1,7]="Long Basis";full[1,9]=3.35;
        full[29,1]=104.10;full[29,4]=6.0;full[29,6]=104.16;full[29,8]=4.0;
        full[32,1]=10.0;full[32,8]=800000.0;
        var read=Observation.Read(full,true);
        Check(read.IsValid && read.Carry==6 && read.Residual==4 && read.Contracts==20 && read.Repo==3.35,"full Excel range mapping and metadata");
        full[12,3]=null;
        var independent=Observation.Read(full,false);
        Check(independent.IsValid && !independent.SelectedBasis.HasValue && !independent.SelectedPnl.HasValue,
            "record decomposition despite selected fair unavailable");
        full[29,4]=7.0;
        Check(!Observation.Read(full,true).IsValid && !Observation.Read(full,true).Carry.HasValue,"invalid decomposition excluded from chart");
        var sample=Sample(time,"1");
        sample.Reason="comma, quote \" and newline\ntext";
        var restored=ObservationJournal.Deserialize(ObservationJournal.Serialize(sample));
        Check(restored.Carry==6 && restored.Reason=="comma, quote \" and newline text" && restored.Contracts==20,"CSV roundtrip and quoted fields");
        sample.Reason="=1+1";
        Check(ObservationJournal.Deserialize(ObservationJournal.Serialize(sample)).Reason.StartsWith("'"),"CSV text formula escape");
        var invalid=Sample(time,"2");invalid.Flag("TIMEOUT","connection");
        var repeated=Sample(time.AddSeconds(1),"3");repeated.Flag("TIMEOUT","connection");
        Check(!ObservationJournal.Retain(invalid,repeated),"invalid heartbeat throttle");
        repeated.TimeUtc=time.AddSeconds(30);
        Check(ObservationJournal.Retain(invalid,repeated) && ObservationJournal.Retain(sample,sample),"heartbeat and unchanged valid snapshots");
        var next=Sample(time.AddSeconds(1),"4");
        Check(ObservationSeries.Connect(sample,next),"chart regular interval");
        next.TimeUtc=time.AddSeconds(6);
        Check(!ObservationSeries.Connect(sample,next),"chart time gap");
        next.TimeUtc=time.AddSeconds(1);next.SessionId="other";
        Check(!ObservationSeries.Connect(sample,next) && !ObservationSeries.Connect(invalid,sample),"chart restart and invalid gap");
        var options=new Options{SessionOnly=false,Stale=5};
        var quality=new ObservationQuality();
        var first=Sample(time,"5");quality.Apply(first,options);
        var unchanged=Sample(time.AddSeconds(5),"6");quality.Apply(unchanged,options);
        var changed=Sample(time.AddSeconds(6),"7");changed.Market=104.21;quality.Apply(changed,options);
        Check(first.IsValid && unchanged.Quality=="UNCHANGED" && changed.IsValid,"unchanged status and recovery");
        var afterHours=Sample(time.AddHours(10),"8");
        quality.Apply(afterHours,new Options());
        Check(afterHours.Quality=="OUTSIDE_SESSION","recording session gate");
        Check(Observation.IdentifySource(@"C:\example\one.xlsx")==Observation.IdentifySource(@"c:\EXAMPLE\ONE.xlsx") &&
            Observation.IdentifySource(@"C:\example\two.xlsx")!=Observation.IdentifySource(@"C:\example\one.xlsx"),"source identity without plaintext path");
        string folder=Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"observation-tests-"+Guid.NewGuid().ToString("N")));
        try {
            using(var journal=new ObservationJournal(folder)){
                journal.Append(sample);int skipped;
                Check(journal.Load(time.AddHours(9).Date,out skipped).Count==1 && skipped==0,"read while recorder open");
            }
            string path=Path.Combine(folder,"20261230.csv");
            File.AppendAllText(path,"partial,record",new UTF8Encoding(false));
            using(var journal=new ObservationJournal(folder)){
                journal.Append(next);int skipped;
                var rows=journal.Load(time.AddHours(9).Date,out skipped);
                Check(rows.Count==2 && skipped==0,"recover partial final write on restart");
                Check(journal.IsArchivePath(path) && !journal.IsArchivePath(Path.Combine(folder,"..","export.csv")),"protect archive from export overwrite");
            }
            File.AppendAllText(path,"bad,row\n",new UTF8Encoding(false));
            using(var journal=new ObservationJournal(folder)){
                int skipped;Check(journal.Load(time.AddHours(9).Date,out skipped).Count==2 && skipped==1,"malformed historical row reported");
                var midnight=Sample(new DateTimeOffset(2026,12,30,15,0,0,TimeSpan.Zero),"9");
                journal.Append(midnight);
                Check(File.Exists(Path.Combine(folder,"20261231.csv")),"KST date rotation");
            }
            string export=Path.Combine(folder,"export");
            Directory.CreateDirectory(export);
            ObservationJournal.Export(Path.Combine(export,"20261230.csv"),new[]{sample,next});
            using(var journal=new ObservationJournal(export)){
                int skipped;Check(journal.Load(time.AddHours(9).Date,out skipped).Count==2,"export historical observations");
            }
            string alien=Path.Combine(folder,"alien");
            Directory.CreateDirectory(alien);File.WriteAllText(Path.Combine(alien,"20261230.csv"),"foreign,header\n");
            bool rejected=false;
            try{using(var journal=new ObservationJournal(alien))journal.Append(sample);}catch(IOException){rejected=true;}
            Check(rejected,"reject incompatible archive before append");
        } finally {
            string parent=Path.GetFullPath(AppDomain.CurrentDomain.BaseDirectory).TrimEnd(Path.DirectorySeparatorChar)+Path.DirectorySeparatorChar;
            if(folder.StartsWith(parent,StringComparison.OrdinalIgnoreCase) && Directory.Exists(folder))Directory.Delete(folder,true);
        }
    }
}
