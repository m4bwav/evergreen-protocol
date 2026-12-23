"""run_limited(cmd, timeout, ...): subprocess.run with a time limit that ends the whole tree. Standard library, Python 3.9+.

subprocess.run(timeout=N) ends only the process it started. That is the shell for shell=True, npm or a .cmd: the program goes on, and on
Windows a call that captures output comes back only when the program is done. A copy of pythonwright's
run_limited.py (0.2.0, https://github.com/m4bwav/pythonwright): change it there first.

    r = run_limited("npm run build", 120, shell=True, capture_output=True, text=True)

Arguments, result and errors are those of subprocess.run. At the limit it ends the command with everything that started, keeps the output
so far in the TimeoutExpired it raises, and is back at once. What a command leaves behind when it ends in time goes on running.
On Windows the command also ends when your script is killed. On macOS and Linux it runs in a session of its own (no terminal to ask from),
and a program that opens one more session, as a daemon or a run_limited inside this one does, is not ended. Nowhere is what a service
starts on its behalf (WMI, a task scheduler, Docker).
"""
import ctypes
import os
import signal
import struct
import subprocess


def _tree(p):
    """(end, let_go) of the process p and all it starts. On Windows p must have been started suspended: here it goes into a job, then runs."""
    if os.name != "nt":
        def end():
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):  # it ended by itself
                pass
        return end, lambda: None
    k, ref = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.c_void_p
    k.CreateJobObjectW.restype = ref
    k.CreateJobObjectW.argtypes = ref, ref
    k.SetInformationJobObject.argtypes = ref, ctypes.c_int, ref, ctypes.c_uint32
    k.AssignProcessToJobObject.argtypes = ref, ref
    k.CloseHandle.argtypes = ref,
    job = k.CreateJobObjectW(None, None)

    def limits(flags):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION is number 9; its flags stand at byte 16
        info = ctypes.create_string_buffer(144 if ctypes.sizeof(ref) == 8 else 112)
        struct.pack_into("<I", info, 16, flags)
        return k.SetInformationJobObject(job, 9, info, len(info))

    if not (job and limits(0x2000) and k.AssignProcessToJobObject(job, int(p._handle))):  # 0x2000: closing the job ends all in it
        error = ctypes.WinError(ctypes.get_last_error())
        p.kill()
        raise error
    ctypes.WinDLL("ntdll").NtResumeProcess(ref(int(p._handle)))
    return lambda: k.CloseHandle(job), lambda: (limits(0), k.CloseHandle(job))


def run_limited(cmd, timeout, input=None, capture_output=False, check=False, **kw):
    if capture_output:
        if kw.get("stdout") is not None or kw.get("stderr") is not None:
            raise ValueError("stdout and stderr arguments may not be used with capture_output.")
        kw["stdout"] = kw["stderr"] = subprocess.PIPE
    if input is not None:
        if kw.get("stdin") is not None:
            raise ValueError("stdin and input arguments may not both be used.")
        kw["stdin"] = subprocess.PIPE
    if os.name == "nt":
        kw["creationflags"] = kw.get("creationflags", 0) | 0x4  # CREATE_SUSPENDED: no child can start before the job holds it
    else:
        kw["start_new_session"] = True
    p = subprocess.Popen(cmd, **kw)
    end, let_go = _tree(p)
    try:
        out, err = p.communicate(input, timeout=timeout)
    except BaseException as e:  # the limit, or Ctrl+C
        end()
        try:
            out, err = p.communicate(timeout=5)
        except subprocess.TimeoutExpired as late:  # a program outside the tree holds the pipe
            out, err = late.output, late.stderr
            p.poll()
        if isinstance(e, subprocess.TimeoutExpired):
            e.output, e.stderr = out, err
        raise
    let_go()
    if check and p.returncode:
        raise subprocess.CalledProcessError(p.returncode, cmd, out, err)
    return subprocess.CompletedProcess(cmd, p.returncode, out, err)
