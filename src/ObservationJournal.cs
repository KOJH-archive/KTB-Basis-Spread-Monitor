using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;

namespace KtbAlerts {
 public sealed class ObservationJournal:IDisposable {
    public const string Header="schema_version,observed_at_utc,observed_at_kst,observation_id,session_id,source_id,contract,selected_model,alert_model,quality,reason,market_price,selected_fair,selected_basis_ticks,spot_equivalent,carry_ticks,rp_fair,residual_ticks,total_basis_ticks,repo_pct,contracts,direction,selected_pnl_won,residual_pnl_won";
    readonly string folder;
    string currentPath;
    StreamWriter writer;
    public ObservationJournal(string folder){this.folder=folder;}
    public string PathFor(DateTime date){return Path.Combine(folder,date.ToString("yyyyMMdd",CultureInfo.InvariantCulture)+".csv");}
    public static bool Retain(Observation previous,Observation sample) {
        return previous==null || sample.IsValid || previous.Quality!=sample.Quality ||
            previous.Reason!=sample.Reason || previous.SessionId!=sample.SessionId ||
            previous.SourceId!=sample.SourceId || previous.Contract!=sample.Contract ||
            (sample.TimeUtc-previous.TimeUtc).TotalSeconds>=30;
    }
    public void Append(Observation sample) {
        string path=PathFor(sample.KoreaTime.Date);
        if(path!=currentPath){
            Dispose();
            Directory.CreateDirectory(folder);
            if(File.Exists(path)){
                using(var reader=new StreamReader(path,Encoding.UTF8)){
                    string header=reader.ReadLine();
                    if(header!=null && header!=Header && !Header.StartsWith(header,StringComparison.Ordinal))
                        throw new IOException("기존 관측 CSV 헤더가 지원 형식과 다릅니다.");
                }
            }
            RecoverTail(path);
            var stream=new FileStream(path,FileMode.Append,FileAccess.Write,FileShare.Read);
            writer=new StreamWriter(stream,new UTF8Encoding(true));
            if(stream.Length==0)writer.WriteLine(Header);
            currentPath=path;
        }
        writer.WriteLine(Serialize(sample));
        writer.Flush();
    }
    static void RecoverTail(string path) {
        if(!File.Exists(path))return;
        using(var stream=new FileStream(path,FileMode.Open,FileAccess.ReadWrite,FileShare.Read)){
            if(stream.Length==0)return;
            stream.Seek(-1,SeekOrigin.End);
            if(stream.ReadByte()==10)return;
            long position=stream.Length-1;
            while(position>=0){
                stream.Position=position;
                if(stream.ReadByte()==10){stream.SetLength(position+1);return;}
                position--;
            }
            stream.SetLength(0);
        }
    }
    public static string Text(string value) {
        value=(value??"").Replace("\r"," ").Replace("\n"," ");
        string trimmed=value.TrimStart();
        if(trimmed.Length>0 && "=+-@".IndexOf(trimmed[0])>=0)value="'"+value;
        return "\""+value.Replace("\"","\"\"")+"\"";
    }
    static string N(double? value){return value.HasValue?value.Value.ToString("G17",CultureInfo.InvariantCulture):"";}
    public static string Serialize(Observation s) {
        return String.Join(",",new[]{"1",s.TimeUtc.ToUniversalTime().ToString("o",CultureInfo.InvariantCulture),
            s.KoreaTime.ToString("o",CultureInfo.InvariantCulture),Text(s.Id),Text(s.SessionId),Text(s.SourceId),
            Text(s.Contract),Text(s.SelectedModel),Text(s.AlertModel),Text(s.Quality),Text(s.Reason),
            N(s.Market),N(s.SelectedFair),N(s.SelectedBasis),N(s.Spot),N(s.Carry),N(s.RpFair),
            N(s.Residual),N(s.Total),N(s.Repo),N(s.Contracts),Text(s.Direction),N(s.SelectedPnl),N(s.ResidualPnl)});
    }
    static string[] Split(string line) {
        var fields=new List<string>();
        var text=new StringBuilder();
        bool quoted=false;
        for(int i=0;i<line.Length;i++){
            char c=line[i];
            if(c=='"'){
                if(quoted && i+1<line.Length && line[i+1]=='"'){text.Append('"');i++;}
                else quoted=!quoted;
            }else if(c==',' && !quoted){fields.Add(text.ToString());text.Clear();}
            else text.Append(c);
        }
        if(quoted)throw new FormatException("Unclosed CSV quote");
        fields.Add(text.ToString());return fields.ToArray();
    }
    static double? ParseNumber(string text) {
        if(text=="")return null;
        double number;
        if(!Double.TryParse(text,NumberStyles.Float,CultureInfo.InvariantCulture,out number) ||
           Double.IsNaN(number)||Double.IsInfinity(number))throw new FormatException("Invalid numeric field");
        return number;
    }
    public static Observation Deserialize(string line) {
        var v=Split(line);
        if(v.Length!=24 || v[0]!="1")throw new FormatException("Unsupported observation schema");
        var s=new Observation {
            TimeUtc=DateTimeOffset.ParseExact(v[1],"o",CultureInfo.InvariantCulture),
            Id=v[3],SessionId=v[4],SourceId=v[5],Contract=v[6],SelectedModel=v[7],AlertModel=v[8],Quality=v[9],Reason=v[10],
            Market=ParseNumber(v[11]),SelectedFair=ParseNumber(v[12]),SelectedBasis=ParseNumber(v[13]),
            Spot=ParseNumber(v[14]),Carry=ParseNumber(v[15]),RpFair=ParseNumber(v[16]),Residual=ParseNumber(v[17]),
            Total=ParseNumber(v[18]),Repo=ParseNumber(v[19]),Contracts=ParseNumber(v[20]),Direction=v[21],
            SelectedPnl=ParseNumber(v[22]),ResidualPnl=ParseNumber(v[23])
        };
        if(s.IsValid && (!s.Carry.HasValue || !s.Residual.HasValue || !s.Total.HasValue ||
            Math.Abs(s.Total.Value-s.Carry.Value-s.Residual.Value)>0.00001))
            throw new FormatException("Invalid carry decomposition");
        return s;
    }
    public List<Observation> Load(DateTime day,out int skipped) {
        skipped=0;
        var result=new List<Observation>();
        string path=PathFor(day);
        if(!File.Exists(path))return result;
        using(var stream=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.ReadWrite))
        using(var reader=new StreamReader(stream,Encoding.UTF8)){
            if(reader.ReadLine()!=Header)throw new FormatException("Unsupported CSV header");
            string line;
            while((line=reader.ReadLine())!=null){
                try{var sample=Deserialize(line);if(sample.KoreaTime.Date==day.Date)result.Add(sample);}
                catch(FormatException){skipped++;}
            }
        }
        result.Sort((a,b)=>a.TimeUtc.CompareTo(b.TimeUtc));
        return result;
    }
    public static void Export(string path,IEnumerable<Observation> samples) {
        using(var writer=new StreamWriter(path,false,new UTF8Encoding(true))){
            writer.WriteLine(Header);
            foreach(var sample in samples)writer.WriteLine(Serialize(sample));
        }
    }
    public bool IsArchivePath(string path) {
        return Path.GetFullPath(path).StartsWith(Path.GetFullPath(folder).TrimEnd(Path.DirectorySeparatorChar)+Path.DirectorySeparatorChar,
            StringComparison.OrdinalIgnoreCase);
    }
    public void Dispose(){
        var closing=writer;writer=null;currentPath=null;
        if(closing!=null)closing.Dispose();
    }
 }
}
