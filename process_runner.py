"""Bounded, file-backed subprocess execution. Windows jobs own only this invocation."""
from __future__ import annotations
import os, re, signal, subprocess, tempfile, time
from pathlib import Path

MAX_CAPTURE=32*1024*1024

class ProcessOutputLimit(RuntimeError):
    pass

class ProcessDeadline(TimeoutError):
    def __init__(self,label,seconds):
        self.label,self.seconds=label,seconds
        super().__init__(f'{label}: timeout after {seconds:g}s; supervised process tree stopped.')

if os.name=='nt':
    import ctypes as C
    from ctypes import wintypes as W
    K=C.WinDLL('kernel32',use_last_error=True)
    def bind(name,args,result):
        f=getattr(K,name); f.argtypes,f.restype=args,result
        return f
    H,D,B,SZ=W.HANDLE,W.DWORD,W.BOOL,C.c_size_t
    create_job=bind('CreateJobObjectW',[C.c_void_p,W.LPCWSTR],H)
    set_job=bind('SetInformationJobObject',[H,C.c_int,C.c_void_p,D],B)
    query_job=bind('QueryInformationJobObject',[H,C.c_int,C.c_void_p,D,C.c_void_p],B)
    assign=bind('AssignProcessToJobObject',[H,H],B)
    terminate=bind('TerminateJobObject',[H,W.UINT],B)
    close=bind('CloseHandle',[H],B)
    snapshot=bind('CreateToolhelp32Snapshot',[D,D],H)
    open_thread=bind('OpenThread',[D,B,D],H)
    resume_thread=bind('ResumeThread',[H],D)
    open_process=bind('OpenProcess',[D,B,D],H)
    class BasicLimits(C.Structure):
        _fields_=[('PerProcessUserTimeLimit',C.c_longlong),('PerJobUserTimeLimit',C.c_longlong),
          ('LimitFlags',D),('MinimumWorkingSetSize',SZ),('MaximumWorkingSetSize',SZ),
          ('ActiveProcessLimit',D),('Affinity',SZ),('PriorityClass',D),('SchedulingClass',D)]
    class IoCounters(C.Structure):
        _fields_=[(k,C.c_ulonglong) for k in ('ReadOperationCount','WriteOperationCount',
                  'OtherOperationCount','ReadTransferCount','WriteTransferCount','OtherTransferCount')]
    class ExtendedLimits(C.Structure):
        _fields_=[('BasicLimitInformation',BasicLimits),('IoInfo',IoCounters),('ProcessMemoryLimit',SZ),
                  ('JobMemoryLimit',SZ),('PeakProcessMemoryUsed',SZ),('PeakJobMemoryUsed',SZ)]
    class Accounting(C.Structure):
        _fields_=[(k,C.c_longlong) for k in ('TotalUserTime','TotalKernelTime','ThisPeriodTotalUserTime',
                 'ThisPeriodTotalKernelTime')]+[(k,D) for k in ('TotalPageFaultCount','TotalProcesses',
                 'ActiveProcesses','TotalTerminatedProcesses')]
    class ThreadEntry(C.Structure):
        _fields_=[('dwSize',D),('cntUsage',D),('th32ThreadID',D),('th32OwnerProcessID',D),
                  ('tpBasePri',W.LONG),('tpDeltaPri',W.LONG),('dwFlags',D)]
    first=bind('Thread32First',[H,C.POINTER(ThreadEntry)],B)
    next_thread=bind('Thread32Next',[H,C.POINTER(ThreadEntry)],B)
    def checked(result):
        if not result: raise C.WinError(C.get_last_error())
        return result
    class Job:
        def __init__(self):
            self.handle=checked(create_job(None,None))
            limits=ExtendedLimits()
            limits.BasicLimitInformation.LimitFlags=0x2000 # KILL_ON_JOB_CLOSE, no breakaway
            try: checked(set_job(self.handle,9,C.byref(limits),C.sizeof(limits)))
            except BaseException:
                self.close()
                raise
        def attach_and_resume(self,proc):
            # CREATE_SUSPENDED ensures descendants cannot start before job assignment.
            ph=checked(open_process(0x0100|0x0001,False,proc.pid))
            try: checked(assign(self.handle,ph))
            finally: close(ph)
            snap=snapshot(4,0) # TH32CS_SNAPTHREAD
            if snap in (None,C.c_void_p(-1).value):
                raise C.WinError(C.get_last_error())
            try:
                entry=ThreadEntry(); entry.dwSize=C.sizeof(entry); found=[]
                ok=first(snap,C.byref(entry))
                while ok:
                    if entry.th32OwnerProcessID==proc.pid: found.append(entry.th32ThreadID)
                    entry.dwSize=C.sizeof(entry)
                    ok=next_thread(snap,C.byref(entry))
                if len(found)!=1:
                    raise RuntimeError('Unable to identify suspended primary thread.')
                th=checked(open_thread(2,False,found[0]))
                try:
                    if resume_thread(th)!=1:
                        raise RuntimeError('Unable to resume supervised process.')
                finally: close(th)
            finally: close(snap)
        def count(self):
            info=Accounting()
            checked(query_job(self.handle,1,C.byref(info),C.sizeof(info),None))
            return info.ActiveProcesses
        def stop(self):
            if self.count():
                checked(terminate(self.handle,124))
                deadline=time.monotonic()+5
                while self.count():
                    if time.monotonic()>=deadline:
                        raise RuntimeError('Process tree shutdown could not be verified.')
                    time.sleep(.05)
        def close(self):
            if self.handle: close(self.handle); self.handle=None

def safe_progress(label,seconds,size,tail=b''):
    """Only allowlisted stage labels and numeric progress; never arbitrary output."""
    match=list(re.finditer(rb'(?m)^\d{1,3}:\d{2}(?:\.\d+)? \+(\d+)(?: -(\d+))?[:\s]',tail))
    detail=''
    if match and len(match[-1][1])<=9 and len(match[-1][2] or b'')<=9:
        detail=f' | Flutter +{int(match[-1][1])} -{int(match[-1][2] or 0)}'
    return f'{label} | {int(seconds)}s | {size} bytes{detail}'

def run(args,*,cwd=None,env=None,timeout=45,stdin=None,combined=False,label='Process',progress=None):
    """No inherited pipes or broad taskkill. If manager dies, Windows closes its Job handle."""
    if timeout<=0: raise ValueError('Timeout must be positive.')
    args=[os.fspath(a) for a in args]; start=time.monotonic()
    with tempfile.TemporaryDirectory(prefix='manager33-command-') as t:
        root=Path(t); out_path,err_path=root/'stdout',root/'stderr'
        with (root/'stdin').open('w+b') as inf,out_path.open('wb') as outf,err_path.open('wb') as errf:
            inf.write(stdin or b''); inf.seek(0)
            job=Job() if os.name=='nt' else None
            proc=None; timed_out=False; limited=False
            try:
                proc=subprocess.Popen(args,cwd=cwd,env=env,stdin=inf,stdout=outf,
                    stderr=subprocess.STDOUT if combined else errf,
                    creationflags=4 if job else 0,start_new_session=(os.name!='nt'))
                if job: job.attach_and_resume(proc)
                last=-3
                while proc.poll() is None:
                    elapsed=time.monotonic()-start
                    if elapsed>=timeout:
                        timed_out=True; break
                    size=out_path.stat().st_size+err_path.stat().st_size
                    if size>MAX_CAPTURE:
                        limited=True; break
                    if progress and elapsed-last>=2:
                        tail=b''
                        if label.startswith('Test Flutter'):
                            try:
                                with out_path.open('rb') as reader:
                                    reader.seek(max(0,out_path.stat().st_size-4096)); tail=reader.read(4096)
                            except OSError: pass
                        progress(safe_progress(label,elapsed,size,tail))
                        last=elapsed
                    try: proc.wait(timeout=min(.15,max(.001,timeout-elapsed)))
                    except subprocess.TimeoutExpired: pass
            finally:
                try:
                    if proc:
                        if job:
                            job.stop()
                            if proc.poll() is None: proc.kill() # assignment failed while suspended
                            proc.wait(timeout=5)
                        else:
                            try: os.killpg(proc.pid,signal.SIGKILL)
                            except ProcessLookupError: pass
                            proc.wait(timeout=5)
                finally:
                    if job: job.close()
            if timed_out or limited or out_path.stat().st_size+err_path.stat().st_size>MAX_CAPTURE:
                if timed_out:
                    if progress: progress(f'{label} | timeout after {timeout:g}s | process tree stopped')
                    err=ProcessDeadline(label,timeout)
                else:
                    err=ProcessOutputLimit(f'{label}: output exceeded capture limit; process tree stopped; partial log retained.')
                with out_path.open('rb') as reader:err.stdout=reader.read(MAX_CAPTURE)
                with err_path.open('rb') as reader:err.stderr=reader.read(max(0,MAX_CAPTURE-len(err.stdout)))
                raise err
        return subprocess.CompletedProcess(args,proc.returncode,out_path.read_bytes(),
                                            b'' if combined else err_path.read_bytes())


