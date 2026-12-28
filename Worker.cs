using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading.Tasks;

// One request at a time. A timed-out pipe is discarded with its process so a
// late response cannot become the answer for the next conversation.
sealed class Worker : IDisposable {
    [DllImport("kernel32.dll", SetLastError=true)]
    static extern IntPtr CreateJobObject(IntPtr attrs, string name);
    [DllImport("kernel32.dll", SetLastError=true)]
    static extern bool SetInformationJobObject(IntPtr job,int info,IntPtr data,uint size);
    [DllImport("kernel32.dll", SetLastError=true)]
    static extern bool AssignProcessToJobObject(IntPtr job,IntPtr process);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);

    readonly string python;
    readonly object gate = new object();
    IntPtr job;
    Process child;
    bool closed;

    public Worker(string executable) { python = executable; }

    void Start() {
        // JobObjectExtendedLimitInformation. LimitFlags follows two LARGE_INTEGERs.
        job = CreateJobObject(IntPtr.Zero,null);
        if(job==IntPtr.Zero) throw new System.ComponentModel.Win32Exception();
        int size = IntPtr.Size==8 ? 144 : 112;
        var info = Marshal.AllocHGlobal(size);
        try {
            Marshal.Copy(new byte[size],0,info,size);
            Marshal.WriteInt32(info,16,0x2000); // JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            if(!SetInformationJobObject(job,9,info,(uint)size))
                throw new System.ComponentModel.Win32Exception();
        } finally { Marshal.FreeHGlobal(info); }
        var psi = new ProcessStartInfo(python,"-I -B stats.py") {
            WorkingDirectory=AppDomain.CurrentDomain.BaseDirectory,
            UseShellExecute=false, CreateNoWindow=true,
            RedirectStandardInput=true, RedirectStandardOutput=true,
            StandardOutputEncoding=Encoding.UTF8
        };
        child=Process.Start(psi);
        if(!AssignProcessToJobObject(job,child.Handle))
            throw new System.ComponentModel.Win32Exception();
    }

    static async Task<string> Exchange(Process p,string title) {
        await p.StandardInput.WriteLineAsync(Convert.ToBase64String(Encoding.UTF8.GetBytes(title))).ConfigureAwait(false);
        await p.StandardInput.FlushAsync().ConfigureAwait(false);
        return await p.StandardOutput.ReadLineAsync().ConfigureAwait(false);
    }

    public string Query(string title,int timeoutMs) {
        lock(gate) {
            if(closed) return "";
            try {
                if(child==null || child.HasExited) { Stop(); Start(); }
                var request=Exchange(child,title);
                if(!request.Wait(timeoutMs)) {
                    request.ContinueWith(t=>GC.KeepAlive(t.Exception),TaskContinuationOptions.OnlyOnFaulted);
                    throw new TimeoutException();
                }
                if(request.Result==null) throw new EndOfStreamException();
                return request.Result;
            } catch {
                Stop();
                throw;
            }
        }
    }

    void Stop() {
        if(job!=IntPtr.Zero) { CloseHandle(job); job=IntPtr.Zero; }
        if(child==null) return;
        try {
            if(!child.WaitForExit(300)) { child.Kill(); child.WaitForExit(500); }
        } catch(InvalidOperationException) {
        } finally { child.Dispose(); child=null; }
    }
    public void Dispose() {
        lock(gate) { closed=true; Stop(); }
    }
}
