"""Exercise the production scan policy without creating a form or reading Codex."""
import os
from pathlib import Path
import subprocess
import tempfile

PROBE = """
using System;
using System.Windows.Automation;

class ScanProbe {
    static void Check(bool condition) {
        if(!condition) throw new Exception("Scan policy check failed");
    }
    static void Main() {
        var policy = new ScanPolicy();
        int calls=0, clears=0, old=0;
        bool ok=policy.TryScan(()=>{
            calls++;
            if(calls==1) {
                old=policy.Sequence;
                throw new ElementNotAvailableException();
            }
        },()=>clears++);
        Check(ok && calls==2 && clears==1);
        var h=new IntPtr(123);
        Check(!policy.Accept(old,h,h));
        Check(!policy.Accept(policy.Sequence,h,IntPtr.Zero));
        Check(policy.Accept(policy.Sequence,h,h));
        Console.WriteLine("PASS retry, superseded scan and foreground switch");
        calls=clears=0;
        ok=policy.TryScan(()=>{calls++;throw new ElementNotAvailableException();},()=>clears++);
        Check(!ok && calls==2 && clears==2);
        try {
            policy.TryScan(()=>{throw new TimeoutException();},()=>clears++);
            throw new Exception("timeout swallowed");
        } catch(TimeoutException) {}
        Check(clears==2);
        Console.WriteLine("PASS bounded stale-element retries and worker error propagation");
        Check(ScanPolicy.DarkPreference(0) && !ScanPolicy.DarkPreference(1));
        Check(!ScanPolicy.DarkPreference(null));
        ScanPolicy.InitialDark();
        Console.WriteLine("PASS initial theme preference");
    }
}
"""

if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    fx = Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319"
    refs = ["/r:"+str(fx/"WPF"/(lib+".dll")) for lib in
            ("UIAutomationClient", "UIAutomationTypes", "WindowsBase")]
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp)/"probe.exe"
        (Path(tmp)/"probe.cs").write_text(PROBE,encoding="ascii")
        subprocess.run([fx/"csc.exe","/nologo","/codepage:65001","/main:ScanProbe",
                        "/out:"+str(exe),*refs,"probe.cs",root/"Worker.cs",root/"Bar.cs"],
                       cwd=tmp,check=True)
        subprocess.run([exe],cwd=tmp,check=True,timeout=10)
