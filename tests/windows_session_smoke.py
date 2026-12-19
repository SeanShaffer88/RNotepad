"""Native Win32 session smoke tests for an isolated build or a disposable VirtualBox guest.

Each case copies the executable to disposable scratch and launches on a
non-interactive desktop. Use only synthetic documents. The normal production
build touches settings and Recent Documents inside a disposable guest only.
"""
import argparse
import ctypes as C
import hashlib
from ctypes import wintypes as W
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import uuid
import winreg

U = C.WinDLL("user32", use_last_error=True)
K = C.WinDLL("kernel32", use_last_error=True)
LRESULT = C.c_ssize_t
WPA, LPA = C.c_size_t, C.c_ssize_t
P = C.c_void_p
ENUM = C.WINFUNCTYPE(W.BOOL, W.HWND, LPA)

def api(dll, name, result, *args):
    f = getattr(dll, name)
    f.restype, f.argtypes = result, args
    return f

create_desktop = api(U, "CreateDesktopW", W.HANDLE, W.LPCWSTR, W.LPCWSTR,
                     P, W.DWORD, W.DWORD, P)
set_desktop = api(U, "SetThreadDesktop", W.BOOL, W.HANDLE)
get_desktop = api(U, "GetThreadDesktop", W.HANDLE, W.DWORD)
close_desktop = api(U, "CloseDesktop", W.BOOL, W.HANDLE)
get_tid = api(K, "GetCurrentThreadId", W.DWORD)
exit_code = api(K, "GetExitCodeProcess", W.BOOL, W.HANDLE, C.POINTER(W.DWORD))
set_error_mode = api(K, "SetErrorMode", W.UINT, W.UINT)
enum = api(U, "EnumWindows", W.BOOL, ENUM, LPA)
get_pid = api(U, "GetWindowThreadProcessId", W.DWORD, W.HWND, C.POINTER(W.DWORD))
get_class = api(U, "GetClassNameW", C.c_int, W.HWND, W.LPWSTR, C.c_int)
get_item = api(U, "GetDlgItem", W.HWND, W.HWND, C.c_int)
enum_children = api(U, "EnumChildWindows", W.BOOL, W.HWND, ENUM, LPA)
is_visible = api(U,"IsWindowVisible", W.BOOL, W.HWND)
find = api(U, "FindWindowExW", W.HWND, W.HWND, W.HWND, W.LPCWSTR, W.LPCWSTR)
send = api(U, "SendMessageTimeoutW", LRESULT, W.HWND, W.UINT, WPA, LPA, W.UINT,
           W.UINT, C.POINTER(WPA))
post = api(U, "PostMessageW", W.BOOL, W.HWND, W.UINT, WPA, LPA)
wait = api(K, "WaitForSingleObject", W.DWORD, W.HANDLE, W.DWORD)
terminate = api(K, "TerminateProcess", W.BOOL, W.HANDLE, W.UINT)
close = api(K, "CloseHandle", W.BOOL, W.HANDLE)
create_file = api(K, "CreateFileW", W.HANDLE, W.LPCWSTR, W.DWORD, W.DWORD, P,
                  W.DWORD, W.DWORD, W.HANDLE)

class Startup(C.Structure):
    _fields_ = [("size", W.DWORD), ("reserved", W.LPWSTR), ("desktop", W.LPWSTR),
                ("title", W.LPWSTR)] + [(name, W.DWORD) for name in
                ("x", "y", "width", "height", "charsX", "charsY", "fill", "flags")] + [
                ("show", W.WORD), ("cbReserved", W.WORD), ("reserved2", P),
                ("stdin", W.HANDLE), ("stdout", W.HANDLE), ("stderr", W.HANDLE)]

class Process(C.Structure):
    _fields_ = [("handle", W.HANDLE), ("thread", W.HANDLE), ("pid", W.DWORD),
                ("tid", W.DWORD)]

create_process = api(K, "CreateProcessW", W.BOOL, W.LPCWSTR, W.LPWSTR, P, P, W.BOOL,
                     W.DWORD, P, W.LPCWSTR, C.POINTER(Startup), C.POINTER(Process))

WAIT_SECONDS = 20

def until(fn, detail):
    end = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < end:
        try:
            value = fn()
        except (FileNotFoundError, PermissionError):
            value = None
        if value:
            return value
        time.sleep(0.03)
    raise AssertionError(detail)

def windows(pid, cls):
    found = []
    @ENUM
    def visit(hwnd, _):
        owner = W.DWORD()
        name = C.create_unicode_buffer(128)
        get_pid(hwnd, C.byref(owner))
        if owner.value == pid and get_class(hwnd, name, len(name)) and name.value == cls:
            found.append(hwnd)
        return True
    enum(visit, 0)
    return found[0] if found else None

def msg(hwnd, code, w=0, l=0):
    result = WPA()
    if not send(hwnd, code, w, l, 2, 3000, C.byref(result)):
        raise C.WinError(C.get_last_error())
    return result.value

def doc(pid):
    hwnd = until(lambda: windows(pid, "Notepad"), "Notepad window missing")
    edit = until(lambda: find(hwnd, None, "Edit", None), "Editor missing")
    return hwnd, edit

def text(edit):
    buf = C.create_unicode_buffer(msg(edit, 0x000E) + 1)
    msg(edit, 0x000D, len(buf), C.addressof(buf))
    return buf.value

def replace(edit, value):
    buf = C.create_unicode_buffer(value)
    msg(edit, 0x00B1, 0, -1)
    msg(edit, 0x00C2, 1, C.addressof(buf))
    assert text(edit) == value, (text(edit), value)
    assert msg(edit, 0x00B8), "Synthetic edit did not become dirty"

def normal_close(proc, hwnd):
    assert post(hwnd, 0x0010, 0, 0)
    assert wait(proc.handle, WAIT_SECONDS * 1000) == 0, (
        "Editor did not close (dialog open)" if windows(proc.pid, "#32770") else
        "Editor did not close (no dialog detected)"
    )

def text_drafts(folder):
    return [p.read_bytes().decode("utf-8-sig") for p in (folder / "Recovery").glob("Draft-*.txt")]

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("isolated_build", type=lambda p: Path(p).resolve())
    ap.add_argument("--work-dir", type=Path, required=True)
    ap.add_argument("--guest-sha256", help="production EXE SHA-256, only on a disposable VirtualBox guest")
    args = ap.parse_args()
    if args.guest_sha256:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\BIOS") as key:
            model = winreg.QueryValueEx(key, "SystemProductName")[0]
        if model != "VirtualBox":
            raise SystemExit("Production tests require a disposable VirtualBox guest.")
        if hashlib.sha256(args.isolated_build.read_bytes()).hexdigest() != args.guest_sha256.lower():
            raise SystemExit("Production EXE does not match the expected SHA-256.")
        for entry in ("session", "session.lock", "Recovery"):
            if (args.isolated_build.parent / entry).exists():
                raise SystemExit("Production test requires a newly extracted portable archive.")
    else:
        cache = args.isolated_build.parent / "CMakeCache.txt"
        if not cache.is_file() or "RNOTEPAD_ISOLATED:BOOL=ON" not in cache.read_text(encoding="utf-8"):
            raise SystemExit("Build with -DRNOTEPAD_ISOLATED=ON and use the EXE in the build folder.")
    desktop_name = "RNotepadRecovery-" + uuid.uuid4().hex
    old = get_desktop(get_tid())
    desktop = create_desktop(desktop_name, None, None, 0, 0x01FF, None)
    if not desktop or not set_desktop(desktop):
        raise C.WinError(C.get_last_error())

    children = []
    # Inherited by test children. Suppress system loader-error boxes, not app dialogs.
    original_error_mode = set_error_mode(0x8003)
    args.work_dir.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="session-smoke-", dir=args.work_dir))
    print(f"Evidence: {root}", flush=True)

    def prepare(label):
        folder = root / label
        folder.mkdir()
        shutil.copyfile(args.isolated_build, folder / "notepad.exe")
        return folder

    def start(folder, *extra, wait_for_doc=True):
        exe = folder / "notepad.exe"
        startup = Startup(size=C.sizeof(Startup), desktop=desktop_name)
        proc = Process()
        argv = C.create_unicode_buffer(subprocess.list2cmdline([str(exe), *map(str, extra)]))
        if not create_process(str(exe), argv, None, None, False, 0, None,
                              str(folder), C.byref(startup), C.byref(proc)):
            raise C.WinError(C.get_last_error())
        close(proc.thread)
        children.append(proc)
        if not wait_for_doc:
            return proc
        try:
            return proc, *doc(proc.pid)
        except AssertionError as error:
            code = W.DWORD()
            if exit_code(proc.handle, C.byref(code)):
                error.add_note(f"Child process status: {code.value:#010x}")
            raise

    try:
        # Use the exact freshly extracted portable package on the first guest case.
        folder = args.isolated_build.parent if args.guest_sha256 else prepare("close")
        proc, hwnd, edit = start(folder)
        replace(edit, "first launch\r\ncaf\u00e9 \U0001f331")
        normal_close(proc, hwnd)
        proc, hwnd, edit = start(folder)
        until(lambda: text(edit) == "first launch\r\ncaf\u00e9 \U0001f331", "close did not restore Unicode")
        assert msg(edit, 0x00B8)
        normal_close(proc, hwnd)
        print("PASS close/reopen, UTF-8 and dirty flag", flush=True)

        folder = prepare("new")
        proc, hwnd, edit = start(folder)
        replace(edit, "draft before New")
        assert post(hwnd, 0x0111, 0x100, 0)
        until(lambda: text_drafts(folder) == ["draft before New"] and text(edit) == "",
              "New did not commit a draft before resetting")
        normal_close(proc, hwnd)
        print("PASS New checkpoints the displaced draft", flush=True)

        folder = prepare("new-blocked")
        (folder / "Recovery").write_text("Synthetic write blocker, not a folder")
        proc, hwnd, edit = start(folder)
        replace(edit, "draft blocked before New")
        assert post(hwnd, 0x0111, 0x100, 0)
        modal = until(lambda: windows(proc.pid, "#32770"), "failed New did not warn")
        assert post(modal, 0x0010, 0, 0)
        until(lambda: not windows(proc.pid, "#32770"), "Dialog did not close")
        assert text(edit) == "draft blocked before New"
        normal_close(proc, hwnd)
        print("PASS failed checkpoint blocks New and preserves the editor", flush=True)

        folder = prepare("open")
        source = folder / "fixture.txt"
        source.write_bytes(b"unmodified fixture\nnext line\n")
        proc, hwnd, edit = start(folder)
        replace(edit, "previous untouched text")
        normal_close(proc, hwnd)
        proc, hwnd, edit = start(folder, source)
        until(lambda: text(edit) == "unmodified fixture\r\nnext line\r\n", "open failed")
        assert not msg(edit, 0x00B8)
        assert text_drafts(folder) == ["previous untouched text"]
        normal_close(proc, hwnd)
        proc, hwnd, edit = start(folder)
        until(lambda: text(edit) == "unmodified fixture\r\nnext line\r\n", "open did not persist")
        assert not msg(edit, 0x00B8)
        assert source.read_bytes() == b"unmodified fixture\nnext line\n"
        replace(edit, "")
        normal_close(proc, hwnd)
        proc, hwnd, edit = start(folder)
        until(lambda: msg(edit, 0x00B8), "zero-length dirty edit was lost")
        assert not text(edit)
        assert b" 3 1 1 " in (folder / "session").read_bytes().split(b"\r\n", 3)[2]
        normal_close(proc, hwnd)
        print("PASS command-line Open preserves displaced edits, clean/blank dirty states and LF metadata", flush=True)

        folder = prepare("file-dialog")
        source = folder / "fixture.txt"
        source.write_bytes(b"chosen via File Open")
        proc, hwnd, edit = start(folder)
        replace(edit, "edit before File Open")
        assert post(hwnd, 0x0111, 0x102, 0)
        modal = until(lambda: windows(proc.pid, "#32770"), "File Open dialog missing")
        filename_buffer = C.create_unicode_buffer(str(source))

        def fill_filename():
            edits = []
            @ENUM
            def find_filename(child, _):
                name = C.create_unicode_buffer(64)
                if get_class(child, name, len(name)) and name.value == "Edit" and is_visible(child):
                    edits.append(child)
                return True
            enum_children(modal, find_filename, 0)
            for filename in edits:
                try:
                    msg(filename, 0x000C, 0, C.addressof(filename_buffer))
                    if text(filename) == str(source):
                        return filename
                except OSError:
                    pass  # Common dialog may replace its initial edit control.
            return None

        until(fill_filename, "File Open filename field not ready")
        assert post(get_item(modal, 1), 0x00F5, 0, 0)
        until(lambda: text(edit) == "chosen via File Open", "File Open did not load chosen file")
        assert text_drafts(folder) == ["edit before File Open"]
        normal_close(proc, hwnd)
        print("PASS File menu Open preserves the displaced draft", flush=True)

        folder = prepare("crash")
        proc, hwnd, edit = start(folder)
        replace(edit, "checkpoint before abrupt stop")
        session = folder / "session"
        until(lambda: session.is_file() and session.read_bytes().endswith(b"checkpoint before abrupt stop"),
              "timer did not persist edits")
        assert terminate(proc.handle, 42)
        assert wait(proc.handle, 5000) == 0
        proc, hwnd, edit = start(folder)
        until(lambda: text(edit) == "checkpoint before abrupt stop", "crash restore failed")
        normal_close(proc, hwnd)
        print("PASS process termination after an actual timed checkpoint", flush=True)

        folder = prepare("concurrent")
        one, hwnd1, edit1 = start(folder)
        two, hwnd2, edit2 = start(folder)
        replace(edit1, "primary editor text")
        replace(edit2, "secondary editor text")
        normal_close(two, hwnd2)
        normal_close(one, hwnd1)
        assert text_drafts(folder) == ["secondary editor text"]
        proc, hwnd, edit = start(folder)
        until(lambda: text(edit) == "primary editor text", "primary session replaced by concurrent window")
        normal_close(proc, hwnd)
        print("PASS simultaneous windows preserve separate drafts", flush=True)

        folder = prepare("write-blocked")
        proc, hwnd, edit = start(folder)
        replace(edit, "last good checkpoint")
        session = folder / "session"
        until(lambda: session.is_file() and session.read_bytes().endswith(b"last good checkpoint"),
              "last checkpoint missing")
        before = session.read_bytes()
        lock = create_file(str(session), 0x80000000, 1, None, 3, 0x80, None)
        assert lock != C.c_void_p(-1).value
        try:
            replace(edit, "in-memory edits survive failure")
            assert post(hwnd, 0x0010, 0, 0)
            modal = until(lambda: windows(proc.pid, "#32770"), "blocked close did not warn")
            assert post(modal, 0x0010, 0, 0)
            until(lambda: not windows(proc.pid, "#32770"), "Dialog did not close")
            assert text(edit) == "in-memory edits survive failure"
            assert session.read_bytes() == before
        finally:
            close(lock)
        normal_close(proc, hwnd)
        print("PASS failed atomic replace preserves previous file and blocks Close", flush=True)

        folder = prepare("corrupt")
        session = folder / "session"
        original = b"NOTEPADDARK-SESSION-2\r\n\r\n0 0 0 -16 3 0 1 20 Consolas\r\ntruncated"
        session.write_bytes(original)
        proc = start(folder, wait_for_doc=False)
        modal = until(lambda: windows(proc.pid, "#32770"), "corrupt session warning missing")
        assert post(modal, 0x0010, 0, 0)
        until(lambda: not windows(proc.pid, "#32770"), "Dialog did not close")
        hwnd, edit = doc(proc.pid)
        replace(edit, "after corruption")
        normal_close(proc, hwnd)
        assert session.read_bytes() == original
        assert text_drafts(folder) == ["after corruption"]
        print("PASS corrupt session remains intact; new edits use an independent draft", flush=True)

        folder = prepare("legacy")
        (folder / "session").write_bytes(b"NOTEPADDARK-SESSION-1\r\n\r\n1 1 0 -16 3 Consolas\r\nlegacy draft")
        proc, hwnd, edit = start(folder)
        until(lambda: text(edit) == "legacy draft", "legacy restore failed")
        normal_close(proc, hwnd)
        assert (folder / "session").read_bytes().startswith(b"NOTEPADDARK-SESSION-2\r\n")
        print("PASS legacy version-1 snapshot migrates", flush=True)
    finally:
        for proc in children:
            if wait(proc.handle, 0) != 0:
                terminate(proc.handle, 1)
                wait(proc.handle, 3000)
            close(proc.handle)
        set_error_mode(original_error_mode)
        set_desktop(old)
        close_desktop(desktop)

if __name__ == "__main__":
    main()
