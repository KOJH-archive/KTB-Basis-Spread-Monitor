using System;
using System.IO;
using System.Xml.Serialization;
using KtbAlerts;

class CarryTests {
    static void Check(bool valid,string name) {
        if(!valid)throw new Exception(name);
        Console.WriteLine("PASS "+name);
    }
    static object[,] Data() {
        var data=(object[,])Array.CreateInstance(typeof(object),new[]{24,10},new[]{1,1});
        data[1,5]="정상";data[4,1]="KTB3F2703";data[5,1]="단말기";
        data[4,3]=104.05;data[4,4]=104.20;data[4,5]=15.0;data[5,3]=104.05;
        data[5,8]=3000000.0;
        data[21,1]=104.10;data[21,4]=6.0;data[21,6]=104.16;data[21,8]=4.0;
        data[24,1]=10.0;data[24,8]=800000.0;
        return data;
    }
    static void Reject(object[,] data,string name) {
        bool rejected=false;
        try{Quote.Read(data,true);}catch(Exception){rejected=true;}
        Check(rejected,name);
    }
    static void Main() {
        var data=Data();
        var standard=Quote.Read(data);
        var residual=Quote.Read(data,true);
        Check(standard.Basis==15 && residual.Basis==4 && residual.Fair==104.16,"independent selected and residual basis");
        Check(residual.Model=="RP 잔여" && residual.Profit.Contains("800,000"),"residual label and PnL");
        data[4,3]=null;data[4,5]=null;data[5,3]=null;
        Check(Quote.Read(data,true).Basis==4,"residual works with unavailable selected terminal fair");
        data[21,4]=7.0;Reject(data,"mixed carry data rejected");
        data=Data();data[24,1]=9.0;Reject(data,"total inconsistency rejected");
        data=Data();data[21,6]="RP 확인";Reject(data,"missing model input rejected");
        var old=(object[,])Array.CreateInstance(typeof(object),new[]{5,8},new[]{1,1});
        old[1,5]="정상";old[4,1]="KTB3F2703";old[5,1]="단말기";
        Reject(old,"old workbook residual blocked");
        var options=new Options{Thresholds=new[]{5.0,-5.0,5.0,5.0}};
        var history=new History();
        var now=new DateTime(2026,12,30,9,0,0);
        Check(history.Update(standard,options,now).Count==1,"standard threshold");
        Check(history.Update(residual,options,now.AddSeconds(1)).Count==0 && history.Current.Low==4,"basis switch resets observed extrema");
        residual.Basis=10;residual.Price=104.26;
        Check(history.Update(residual,options,now.AddSeconds(2)).Count==2,"residual threshold and rebound");
        Check(history.Update(residual,options,now.AddSeconds(3)).Count==0,"residual repeated value suppressed");
        var serializer=new XmlSerializer(typeof(Options));
        using(var text=new StringReader("<Options><PriceMode>true</PriceMode></Options>")) {
            var legacy=(Options)serializer.Deserialize(text);
            Check(legacy.PriceMode && !legacy.ResidualMode && legacy.RecordObservations,"legacy settings migration");
        }
        ObservationTests.Run();
    }
}
