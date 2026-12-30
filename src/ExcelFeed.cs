using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

namespace KtbAlerts {
 sealed class ExcelFeed {
    delegate bool WindowVisitor(IntPtr handle,IntPtr state);
    [DllImport("user32.dll")] static extern bool EnumWindows(WindowVisitor visit,IntPtr state);
    [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr parent,WindowVisitor visit,IntPtr state);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h,StringBuilder name,int size);
    [DllImport("oleacc.dll")] static extern int AccessibleObjectFromWindow(IntPtr h,uint id,ref Guid iid,[MarshalAs(UnmanagedType.IDispatch)]out object result);
    readonly string file;
    readonly Action<FeedFrame> report;
    readonly Func<bool> residual;
    volatile bool done;
    dynamic sheet;
    public ExcelFeed(string file,Action<FeedFrame> report,Func<bool> residual=null) {
        this.file=file; this.report=report; this.residual=residual??(()=>false);
        var worker=new Thread(Run){IsBackground=true};
        worker.SetApartmentState(ApartmentState.STA);
        worker.Start();
    }
    public void Stop(){ done=true; }
    bool Find(dynamic app) {
        for(int i=1;i<=app.Workbooks.Count;i++){
            dynamic book=app.Workbooks[i];
            if(String.Equals((string)book.FullName,file,StringComparison.OrdinalIgnoreCase)){
                sheet=book.Worksheets["Dashboard"];
                return true;
            }
        }
        return false;
    }
    void Connect(){
        try { if(Find(Marshal.GetActiveObject("Excel.Application"))) return; } catch(COMException){}
        var windows=new List<IntPtr>();
        EnumWindows(delegate(IntPtr h,IntPtr unused){
            var name=new StringBuilder(64);
            GetClassName(h,name,64);
            if(name.ToString()=="XLMAIN")windows.Add(h);
            return true;
        },IntPtr.Zero);
        foreach(var handle in windows){
            try {
                IntPtr child=IntPtr.Zero;
                EnumChildWindows(handle,delegate(IntPtr h, IntPtr unused){
                    var name=new StringBuilder(64);
                    GetClassName(h,name,64);
                    if(name.ToString()!="EXCEL7")return true;
                    child=h;
                    return false;
                },IntPtr.Zero);
                object window;
                Guid iid=new Guid("00020400-0000-0000-C000-000000000046");
                if(child!=IntPtr.Zero && AccessibleObjectFromWindow(child,0xfffffff0,ref iid,out window)==0 &&
                   Find(((dynamic)window).Application))return;
            }catch(COMException){}
        }
        throw new Exception("연결 대기 · 지정한 파일을 Excel에서 열어 주세요");
    }
    void Run(){
        while(!done){
            var frame=new FeedFrame();
            try{
                if(sheet==null)Connect();
                if(!String.Equals((string)sheet.Parent.FullName,file,StringComparison.OrdinalIgnoreCase)){
                    sheet=null;
                    throw new Exception("파일 경로 변경 · 다시 연결 중");
                }
                if((int)sheet.Application.Calculation==-4135)throw new Exception("감시 보류 · Excel 수동 계산 모드");
                if((int)sheet.Application.CalculationState==1)throw new Exception("Excel 계산 중");
                dynamic range=sheet.Range["C4:L35"];
                object[,] values;
                try{values=(object[,])range.Value2;}finally{Marshal.ReleaseComObject(range);}
                bool useResidual=residual();
                frame.Sample=Observation.Read(values,useResidual);
                frame.Quote=Quote.Read(Observation.QuoteRange(values),useResidual);
            }catch(COMException){sheet=null;frame.Error="Excel 응답 대기 · 편집 또는 연결 상태 확인";}
             catch(Exception ex){frame.Error=ex.Message;}
            if(frame.Sample==null)frame.Sample=Observation.Unavailable(frame.Error);
            report(frame);
            Thread.Sleep(sheet==null?2400:1000);
        }
        sheet=null;
    }
 }
}
