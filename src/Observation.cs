using System;
using System.Security.Cryptography;
using System.Text;

namespace KtbAlerts {
 public class Observation {
    public const string Valid = "VALID";
    public DateTimeOffset TimeUtc;
    public string Id="", SessionId="", SourceId="", Contract="", SelectedModel="", AlertModel="", Quality="", Reason="";
    public double? Market,SelectedFair,SelectedBasis,Spot,Carry,RpFair,Residual,Total,Repo,Contracts,SelectedPnl,ResidualPnl;
    public string Direction="";
    public DateTimeOffset KoreaTime {get{return TimeUtc.ToOffset(TimeSpan.FromHours(9));}}
    public bool IsValid {get{return Quality==Valid;}}
    public static object[,] QuoteRange(object[,] full) {
        var part=(object[,])Array.CreateInstance(typeof(object),new[]{24,10},new[]{1,1});
        for(int row=1;row<=24;row++)
            for(int col=1;col<=10;col++) part[row,col]=full[row+8,col];
        return part;
    }
    static double? Number(object value) {
        if(!(value is double))return null;
        double number=(double)value;
        return Double.IsNaN(number)||Double.IsInfinity(number)?(double?)null:number;
    }
    public static string IdentifySource(string path) {
        using(var sha=SHA256.Create()){
            var bytes=sha.ComputeHash(Encoding.UTF8.GetBytes(path.ToUpperInvariant()));
            return BitConverter.ToString(bytes,0,8).Replace("-","").ToLowerInvariant();
        }
    }
    public static Observation Unavailable(string reason) {
        return new Observation{TimeUtc=DateTimeOffset.UtcNow,Quality="EXCEL_UNAVAILABLE",Reason=reason};
    }
    public static Observation Read(object[,] full,bool residualMode) {
        var data=QuoteRange(full);
        var sample=new Observation {
            TimeUtc=DateTimeOffset.UtcNow,Contract=Convert.ToString(data[4,1]),
            SelectedModel=Convert.ToString(data[5,1]),AlertModel=residualMode?"RP 잔여":"대시보드",
            Market=Number(data[4,4]),SelectedFair=Number(data[4,3]),SelectedBasis=Number(data[4,5]),
            Repo=Number(full[1,9]),Direction=Convert.ToString(full[1,7]),Contracts=Number(data[4,7]),
            SelectedPnl=Number(data[5,8]),ResidualPnl=Number(data[24,8])
        };
        try{Quote.Read(data,false);}
        catch(Exception){sample.SelectedFair=null;sample.SelectedBasis=null;sample.SelectedPnl=null;}
        try {
            var q=Quote.Read(data,true);
            sample.Spot=Number(data[21,1]);sample.Carry=Number(data[21,4]);
            sample.RpFair=q.Fair;sample.Residual=q.Basis;sample.Total=Number(data[24,1]);
            sample.Quality=Valid;
        }catch(Exception ex) {
            sample.Quality="DECOMPOSITION_UNAVAILABLE";
            sample.Reason=ex.Message;
        }
        sample.SelectedPnl=ValidatePnl(sample.SelectedPnl,sample.SelectedBasis,sample.Contracts,sample.Direction);
        sample.ResidualPnl=ValidatePnl(sample.ResidualPnl,sample.Residual,sample.Contracts,sample.Direction);
        return sample;
    }
    static double? ValidatePnl(double? pnl,double? basis,double? contracts,string direction) {
        if(!pnl.HasValue || !basis.HasValue || !contracts.HasValue || contracts.Value<0 ||
           contracts.Value!=Math.Truncate(contracts.Value) || (direction!="Long Basis" && direction!="Short Basis"))return null;
        double expected=Math.Round(basis.Value*contracts.Value*10000*(direction=="Long Basis"?1:-1),0,MidpointRounding.AwayFromZero);
        return Math.Abs(expected-pnl.Value)<=1?pnl:null;
    }
    public void Flag(string quality,string reason) {Quality=quality;Reason=reason;}
 }
 public sealed class FeedFrame {
    public Quote Quote;
    public string Error;
    public Observation Sample;
 }
 public sealed class ObservationQuality {
    Observation last;
    DateTimeOffset changed;
    public void Apply(Observation sample,Options options) {
        if(!options.InSession(sample.KoreaTime.DateTime)){
            sample.Flag("OUTSIDE_SESSION","설정 시간 외");
            return;
        }
        if(!sample.IsValid)return;
        if(last==null || last.Market!=sample.Market || last.RpFair!=sample.RpFair ||
           last.Contract!=sample.Contract)changed=sample.TimeUtc;
        last=sample;
        if((sample.TimeUtc-changed).TotalSeconds>=options.Stale)
            sample.Flag("UNCHANGED","시장가와 RP 이론가 무변동");
    }
 }
}
