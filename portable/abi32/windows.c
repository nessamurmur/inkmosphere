// Marshal Blood's Windows handle, polling and overlapped I/O records for
// Win32. Keep OVERLAPPED at its original pinned address for IOCP.
#define WIN32_LEAN_AND_MEAN
#include "common.h"
#include <windows.h>
#include <winsock2.h>
#include <winternl.h>

void *n__aligned_malloc(u64 n, u64 a) {
    return n > PTRDIFF_MAX || a > PTRDIFF_MAX ? NULL : _aligned_malloc(n, a);
}
void *n___p___argv(void) { return &n_argv; }
void *n___p__environ(void) { return &n_environ; }

static void sysinfo(u64 *p, SYSTEM_INFO *s) {
    p[0] = s->dwOemId | ((u64)s->dwPageSize << 32);
    p[1] = WIDE(s->lpMinimumApplicationAddress);
    p[2] = WIDE(s->lpMaximumApplicationAddress);
    p[3] = s->dwActiveProcessorMask;
    p[4] = s->dwNumberOfProcessors | ((u64)s->dwProcessorType << 32);
    p[5] = s->dwAllocationGranularity | ((u64)s->wProcessorLevel << 32) |
           ((u64)s->wProcessorRevision << 48);
}
void n_GetSystemInfo(u64 *p) {
    SYSTEM_INFO s;
    GetSystemInfo(&s);
    sysinfo(p, &s);
}
void n_GetNativeSystemInfo(u64 *p) {
    SYSTEM_INFO s;
    GetNativeSystemInfo(&s);
    sysinfo(p, &s);
}
int n_DuplicateHandle(HANDLE a, u64 src, HANDLE b, u64 *out, u32 access, int inherit, u32 options) {
    HANDLE h = NULL;
    int r = DuplicateHandle(a, PTR(src), b, &h, access, inherit, options);
    *out = WIDE(h);
    return r;
}
u64 n_CreateFileW(LPCWSTR path, u32 access, u32 shared, u64 *sa, u32 action, u32 flags, u64 template) {
    SECURITY_ATTRIBUTES sec = {sizeof(sec), NULL, FALSE};
    if (sa) {
        sec.lpSecurityDescriptor = PTR(sa[1]);
        sec.bInheritHandle = sa[2];
    }
    HANDLE h = CreateFileW(path, access, shared, sa ? &sec : NULL, action, flags, PTR(template));
    return h == INVALID_HANDLE_VALUE ? UINT64_MAX : WIDE(h);
}
static OVERLAPPED *overlapped(u64 *ov) {
    if (!ov)
        return NULL;
    OVERLAPPED *p = (void *)ov;
    u64 pos = ov[2], ev = ov[3];
    memset(p, 0, sizeof(*p));
    p->Offset = pos;
    p->OffsetHigh = pos >> 32;
    p->hEvent = PTR(ev);
    return p;
}
int n_ReadFile(HANDLE h, void *buf, u32 n, DWORD *count, u64 *ov) {
    return ReadFile(h, buf, n, count, overlapped(ov));
}
int n_WriteFile(HANDLE h, void *buf, u32 n, DWORD *count, u64 *ov) {
    return WriteFile(h, buf, n, count, overlapped(ov));
}
int n_LockFileEx(u64 h, u32 flags, u32 reserved, u32 low, u32 high, u64 *ov) {
    return LockFileEx(PTR(h), flags, reserved, low, high, overlapped(ov));
}
int n_UnlockFileEx(u64 h, u32 reserved, u32 low, u32 high, u64 *ov) {
    return UnlockFileEx(PTR(h), reserved, low, high, overlapped(ov));
}

int n_WSAPoll(u64 *out, u32 count, int milliseconds) {
    WSAPOLLFD local[256];
    if (count > 256) {
        WSASetLastError(WSAEINVAL);
        return SOCKET_ERROR;
    }
    for (u32 i = 0; i < count; i++)
        local[i] = (WSAPOLLFD){out[2 * i], out[2 * i + 1], 0};
    int n = WSAPoll(local, count, milliseconds);
    for (u32 i = 0; i < count; i++)
        out[2 * i + 1] =
            (u32)(unsigned short)local[i].events | ((u32)(unsigned short)local[i].revents << 16);
    return n;
}
int n_GetQueuedCompletionStatusEx(u64 port, u64 *out, u32 count, DWORD *got, u32 ms, int alertable) {
    OVERLAPPED_ENTRY batch[128];
    int ok =
        GetQueuedCompletionStatusEx(PTR(port), batch, count < 128 ? count : 128, got, ms, alertable);
    if (ok)
        for (u32 i = 0; i < *got; i++) {
            out[4 * i] = batch[i].lpCompletionKey;
            out[4 * i + 1] = WIDE(batch[i].lpOverlapped);
            out[4 * i + 2] = batch[i].Internal;
            out[4 * i + 3] = batch[i].dwNumberOfBytesTransferred;
        }
    return ok;
}
int n_SetInformationJobObject(u64 job, u32 kind, u64 *data, u32 n) {
    if (kind == JobObjectAssociateCompletionPortInformation) {
        JOBOBJECT_ASSOCIATE_COMPLETION_PORT config = {PTR(data[0]), PTR(data[1])};
        return SetInformationJobObject(PTR(job), kind, &config, sizeof(config));
    }
    if (kind == JobObjectExtendedLimitInformation) {
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION config = {0};
        config.BasicLimitInformation.LimitFlags = data[2];
        return SetInformationJobObject(PTR(job), kind, &config, sizeof(config));
    }
    SetLastError(ERROR_INVALID_PARAMETER);
    return 0;
}
int n_UpdateProcThreadAttribute(void *p, u32 f, u64 type, u64 *arg, u64 n, void *prev, void *size) {
    if (type != PROC_THREAD_ATTRIBUTE_HANDLE_LIST || n % 8) {
        SetLastError(ERROR_INVALID_PARAMETER);
        return 0;
    }
    // The list stays pinned until the caller deletes the attribute list.
    for (u32 i = 0; i < n / 8; i++)
        ((HANDLE *)arg)[i] = PTR(arg[i]);
    return UpdateProcThreadAttribute(p, f, type, arg, n / 2, prev, size);
}
int n_CreateProcessW(WCHAR *app, WCHAR *cmd, void *ps, void *ts, int inherit, u32 flags, void *env,
                     WCHAR *dir, u64 *in, u64 *out) {
    STARTUPINFOEXW si = {0};
    PROCESS_INFORMATION pi = {0};
    si.StartupInfo.cb = (flags & EXTENDED_STARTUPINFO_PRESENT) ? sizeof(si) : sizeof(si.StartupInfo);
    si.StartupInfo.dwFlags = (in[7] >> 32);
    si.StartupInfo.hStdInput = PTR(in[10]);
    si.StartupInfo.hStdOutput = PTR(in[11]);
    si.StartupInfo.hStdError = PTR(in[12]);
    if (flags & EXTENDED_STARTUPINFO_PRESENT)
        si.lpAttributeList = PTR(in[13]);
    int r = CreateProcessW(app, cmd, ps, ts, inherit, flags, env, dir, &si.StartupInfo, &pi);
    out[0] = WIDE(pi.hProcess);
    out[1] = WIDE(pi.hThread);
    out[2] = pi.dwProcessId | ((u64)pi.dwThreadId << 32);
    return r;
}
extern void blood_win_fls_dtor(u64);
extern void blood_rt_lockdep_tls_dtor(u64);
static void CALLBACK fls(void *p) { blood_win_fls_dtor(WIDE(p)); }
static void CALLBACK lockdep(void *p) { blood_rt_lockdep_tls_dtor(WIDE(p)); }
u32 n_FlsAlloc(void *callback) {
    if (!callback)
        return FlsAlloc(NULL);
    if (callback == blood_win_fls_dtor)
        return FlsAlloc(fls);
    if (callback == blood_rt_lockdep_tls_dtor)
        return FlsAlloc(lockdep);
    return FLS_OUT_OF_INDEXES;
}
struct thread_start {
    u32 (*fn)(u64);
    u64 arg;
};
static DWORD WINAPI enter(void *ptr) {
    struct thread_start t = *(struct thread_start *)ptr;
    free(ptr);
    return t.fn(t.arg);
}
u64 n_CreateThread(void *sa, u64 stack, void *fn, void *p, u32 flags, DWORD *id) {
    struct thread_start *t = malloc(sizeof(*t));
    if (!t) {
        SetLastError(ERROR_NOT_ENOUGH_MEMORY);
        return 0;
    }
    t->fn = fn;
    t->arg = WIDE(p);
    HANDLE h = CreateThread(sa, stack, enter, t, flags, id);
    if (!h)
        free(t);
    return WIDE(h);
}
static u32 nt_create(u64 *out, u32 mode, u64 attrs, u64 io, u64 alloc, u32 flags, u32 share, u32 disp,
                     u32 opts, u64 ea, u32 len) {
    u64 *src = PTR(attrs), *txt = PTR(src[2]);
    UNICODE_STRING name = {(USHORT)txt[0], (USHORT)(txt[0] >> 16), PTR(txt[1])};
    OBJECT_ATTRIBUTES oa = {sizeof(oa), PTR(src[1]), &name, (ULONG)src[3], PTR(src[4]), PTR(src[5])};
    HANDLE h = NULL;
    u32 r = NtCreateFile(&h, mode, &oa, PTR(io), PTR(alloc), flags, share, disp, opts, PTR(ea), len);
    *out = WIDE(h);
    return r;
}
// On Win32 RootDirectory occupies bytes 4..8 of FILE_RENAME_INFO.
// Keep the source untouched in case the caller retries with other flags.
static void *rename_record(void *src, u32 n) {
    if (n < 20)
        return NULL;
    unsigned char *record = malloc(n - 8);
    if (!record)
        return NULL;
    memcpy(record, src, 4);
    memcpy(record + 4, (unsigned char *)src + 8, 4);
    memcpy(record + 8, (unsigned char *)src + 16, n - 16);
    return record;
}
int n_SetFileInformationByHandle(u64 h, u32 kind, void *data, u32 n) {
    if (kind != FileRenameInfo && kind != 22)
        return SetFileInformationByHandle(PTR(h), kind, data, n);
    void *record = rename_record(data, n);
    if (!record) {
        SetLastError(ERROR_NOT_ENOUGH_MEMORY);
        return FALSE;
    }
    int ok = SetFileInformationByHandle(PTR(h), kind, record, n - 8);
    DWORD last = GetLastError();
    free(record);
    SetLastError(last);
    return ok;
}
static u32 nt_set(u64 h, u64 io, u64 data, u32 n, u32 kind) {
    if (kind != FileRenameInformation)
        return NtSetInformationFile(PTR(h), PTR(io), PTR(data), n, kind);
    void *record = rename_record(PTR(data), n);
    if (!record)
        return 0xc0000017;
    u32 status = NtSetInformationFile(PTR(h), PTR(io), record, n - 8, kind);
    free(record);
    return status;
}
static u32 nt_status(u32 n) { return RtlNtStatusToDosError(n); }
void *n_GetProcAddress(u64 mod, const char *name) {
    if (!strcmp(name, "RtlNtStatusToDosError"))
        return nt_status;
    if (!strcmp(name, "NtCreateFile"))
        return nt_create;
    if (!strcmp(name, "NtSetInformationFile"))
        return nt_set;
    return NULL;
}
