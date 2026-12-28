"""Launch only an isolated console probe, never the installed MiniBar."""
import os
from pathlib import Path
import sys
import tempfile
import subprocess
import ctypes

PROBE = """
using System;
using System.Diagnostics;
using System.Threading;
class Probe {
    static void Main(string[] args) {
        using(var worker=new Worker(args[0])) {
            int pid=int.Parse(worker.Query("ping",3000));
            if(args.Length>1) {
                Console.WriteLine(pid);
                Console.Out.Flush();
                Thread.Sleep(10000);
                return;
            }
            foreach(string command in new[]{"exit","stall"}) {
                bool rejected=false;
                using(var p=Process.GetProcessById(pid)) {
                    try {worker.Query(command,600);}
                    catch(System.IO.EndOfStreamException) {rejected=command=="exit";}
                    catch(TimeoutException) {rejected=command=="stall";}
                    if(!rejected||!p.WaitForExit(1500))throw new Exception(command);
                }
                pid=int.Parse(worker.Query("ping",3000));
                Console.WriteLine("PASS "+command+" and restart");
            }
        }
    }
}
"""
PEER = """
import sys, base64, time, os
for line in sys.stdin:
    command=base64.b64decode(line).decode()
    if command=='exit': sys.exit(0)
    if command=='stall': time.sleep(60)
    print(os.getpid(),flush=True)
"""

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        (path/"probe.cs").write_text(PROBE,encoding="ascii")
        (path/"stats.py").write_text(PEER,encoding="ascii")
        compiler = Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        subprocess.run([compiler,"/nologo","/out:probe.exe","probe.cs",
                        Path(__file__).resolve().with_name("Worker.cs")],cwd=tmp,check=True)
        cmd = [path/"probe.exe",sys.executable]
        subprocess.run(cmd,check=True,timeout=15)
        kernel = ctypes.windll.kernel32
        kernel.OpenProcess.restype = ctypes.c_void_p
        with subprocess.Popen(cmd+["parent"],stdout=subprocess.PIPE) as parent:
            pid = int(parent.stdout.readline())
            handle = ctypes.c_void_p(kernel.OpenProcess(0x100000,False,pid))
            assert handle.value
            try:
                parent.kill()
                parent.wait(timeout=3)
                assert kernel.WaitForSingleObject(handle,3000)==0
                print("PASS forced parent exit cleans child")
            finally:
                kernel.CloseHandle(handle)
