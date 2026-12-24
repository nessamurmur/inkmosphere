// Translate Linux amd64 records used by the Blood PAL into glibc's
// native off64_t, time64, stat, network and process ABIs.
#define _GNU_SOURCE 1
#define _FILE_OFFSET_BITS 64
#define _TIME_BITS 64
#include "common.h"
#include <dlfcn.h>
#include <fcntl.h>
#include <ifaddrs.h>
#include <poll.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <spawn.h>
#include <sys/auxv.h>
#include <sys/epoll.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

int n_posix_memalign(void **p, u64 a, u64 n) {
    if (a > PTRDIFF_MAX || n > PTRDIFF_MAX)
        return ENOMEM;
    return posix_memalign(p, a, n);
}
int n_mprotect(u64 p, u64 n, int f) { return mprotect(PTR(p), n, f); }
int n_madvise(u64 p, u64 n, int f) { return madvise(PTR(p), n, f); }
int n_munmap(u64 p, u64 n) { return munmap(PTR(p), n); }
u64 n_mmap(u64 p, u64 size, int prot, int flags, int fd, s64 off) {
    if (size > PTRDIFF_MAX) {
        errno = ENOMEM;
        return UINT64_MAX;
    }
    void *mem = mmap(PTR(p), size, prot, flags, fd, off);
    return mem == MAP_FAILED ? UINT64_MAX : WIDE(mem);
}
u64 n_getcwd(char *out, u64 size) { return WIDE(getcwd(out, size)); }
s64 n_readlink(const char *path, void *buf, u64 n) { return readlink(path, buf, n); }
s64 n_read(int f, void *buf, u64 n) { return read(f, buf, n); }
s64 n_write(int f, const void *buf, u64 n) { return write(f, buf, n); }
s64 n_pread(int f, void *buf, u64 n, s64 off) { return pread(f, buf, n, off); }
s64 n_pwrite(int f, const void *buf, u64 n, s64 off) { return pwrite(f, buf, n, off); }
s64 n_send(int f, const void *buf, u64 n, int flags) { return send(f, buf, n, flags); }
s64 n_recv(int f, void *buf, u64 n, int flags) { return recv(f, buf, n, flags); }
int n_getentropy(void *buf, u64 n) { return getentropy(buf, n); }
static int native_flags(int f) {
    return (f & ~0740000) | ((f & 040000) ? O_DIRECT : 0) | ((f & 0100000) ? O_LARGEFILE : 0) |
           ((f & 0200000) ? O_DIRECTORY : 0) | ((f & 0400000) ? O_NOFOLLOW : 0);
}
int n_open(const char *path, int flags, ...) {
    va_list a;
    va_start(a, flags);
    int mode = flags & O_CREAT ? va_arg(a, int) : 0;
    va_end(a);
    return open(path, native_flags(flags), mode);
}
int n_openat(int d, const char *path, int flags, ...) {
    va_list a;
    va_start(a, flags);
    int mode = flags & O_CREAT ? va_arg(a, int) : 0;
    va_end(a);
    return openat(d, path, native_flags(flags), mode);
}
int n_ftruncate(int f, s64 off) { return ftruncate(f, off); }
static void put_stat(u64 *out, const struct stat *st) {
    memset(out, 0, 144);
    out[0] = st->st_dev;
    out[1] = st->st_ino;
    out[2] = st->st_nlink;
    out[3] = st->st_mode | ((u64)st->st_uid << 32);
    out[4] = st->st_gid;
    out[5] = st->st_rdev;
    out[6] = st->st_size;
    out[7] = st->st_blksize;
    out[8] = st->st_blocks;
    out[9] = st->st_atim.tv_sec;
    out[10] = st->st_atim.tv_nsec;
    out[11] = st->st_mtim.tv_sec;
    out[12] = st->st_mtim.tv_nsec;
    out[13] = st->st_ctim.tv_sec;
    out[14] = st->st_ctim.tv_nsec;
}
int n_fstat(int f, u64 *out) {
    struct stat st;
    if (fstat(f, &st))
        return -1;
    put_stat(out, &st);
    return 0;
}
int n_fstatat(int f, const char *path, u64 *out, int flags) {
    struct stat st;
    if (fstatat(f, path, &st, flags))
        return -1;
    put_stat(out, &st);
    return 0;
}
int n_lstat(const char *path, u64 *out) { return n_fstatat(AT_FDCWD, path, out, AT_SYMLINK_NOFOLLOW); }
s64 n_sysconf(int f) { return sysconf(f); }
u64 n_getauxval(u64 type) { return getauxval(type); }
u64 n_dlsym(u64 h, const char *name) { return WIDE(dlsym(PTR(h), name)); }
int n_poll(struct pollfd *p, u64 n, int ms) { return poll(p, n, ms); }
u64 n_signal(int sig, u64 fn) {
    void *r = signal(sig, PTR(fn));
    return r == SIG_ERR ? UINT64_MAX : WIDE(r);
}
int n_sigaction(int sig, const u64 *in, u64 *out) {
    struct sigaction act = {0}, old = {0};
    if (in) {
        act.sa_handler = PTR(in[0]);
        memcpy(&act.sa_mask, in + 1, sizeof(sigset_t));
        act.sa_flags = in[17];
    }
    int r = sigaction(sig, in ? &act : NULL, out ? &old : NULL);
    if (r == 0 && out) {
        out[0] = WIDE(old.sa_handler);
        memcpy(out + 1, &old.sa_mask, sizeof(sigset_t));
        out[17] = old.sa_flags;
        out[18] = 0;
    }
    return r;
}
int n_sigaltstack(u64 *in, u64 *out) {
    stack_t ss = {0}, old = {0};
    if (in) {
        ss.ss_sp = PTR(in[0]);
        ss.ss_flags = in[1];
        ss.ss_size = in[2];
    }
    int rc = sigaltstack(in ? &ss : NULL, out ? &old : NULL);
    if (rc == 0 && out) {
        out[0] = WIDE(old.ss_sp);
        out[1] = old.ss_flags;
        out[2] = old.ss_size;
    }
    return rc;
}
int n_clock_gettime(int clock, s64 *out) {
    struct timespec ts;
    int r = clock_gettime(clock, &ts);
    if (!r) {
        out[0] = ts.tv_sec;
        out[1] = ts.tv_nsec;
    }
    return r;
}
int n_nanosleep(s64 *time, s64 *remaining) {
    struct timespec ts = {time[0], time[1]}, rem = {0};
    int r = nanosleep(&ts, &rem);
    if (remaining) {
        remaining[0] = rem.tv_sec;
        remaining[1] = rem.tv_nsec;
    }
    return r;
}
u64 n_pthread_self(void) { return pthread_self(); }
int n_pthread_attr_setguardsize(void *p, u64 n) { return pthread_attr_setguardsize(p, n); }
int n_pthread_attr_setstacksize(void *p, u64 n) { return pthread_attr_setstacksize(p, n); }
int n_sched_getaffinity(int pid, u64 n, u64 buf) { return sched_getaffinity(pid, n, PTR(buf)); }

int n_posix_spawnp(pid_t *pid, char *path, void *fa, void *att, char **args, char **env) {
    return posix_spawnp(pid, path, fa, att, args, env);
}
int n_getifaddrs(void **out) {
    struct ifaddrs *list = NULL;
    if (getifaddrs(&list))
        return -1;
    if (!list) {
        *out = NULL;
        return 0;
    }
    size_t count = 0;
    for (struct ifaddrs *p = list; p; p = p->ifa_next)
        count++;
    u64 *data = calloc(1 + 7 * count, sizeof(u64));
    if (!data) {
        freeifaddrs(list);
        return -1;
    }
    data[0] = WIDE(list);
    u64 *ptr = data + 1;
    *out = ptr;
    for (struct ifaddrs *p = list; p; p = p->ifa_next, ptr += 7) {
        ptr[0] = p->ifa_next ? WIDE(ptr + 7) : 0;
        ptr[1] = WIDE(p->ifa_name);
        ptr[2] = p->ifa_flags;
        ptr[3] = WIDE(p->ifa_addr);
    }
    return 0;
}
void n_freeifaddrs(u64 *p) {
    if (p) {
        freeifaddrs(PTR(p[-1]));
        free(p - 1);
    }
}
struct entry {
    u32 flags;
    u64 token;
} __attribute__((packed));
int n_epoll_ctl(int e, int op, int f, const struct entry *in) {
    struct epoll_event ev = {0};
    if (in) {
        ev.events = in->flags;
        ev.data.u64 = in->token;
    }
    return epoll_ctl(e, op, f, in ? &ev : NULL);
}
int n_epoll_wait(int e, struct entry *out, int count, int timeout) {
    struct epoll_event ev[256];
    int n = epoll_wait(e, ev, count < 256 ? count : 256, timeout);
    for (int i = 0; i < n; i++) {
        out[i].flags = ev[i].events;
        out[i].token = ev[i].data.u64;
    }
    return n;
}
// These are the syscall numbers and argument widths emitted for Linux
// amd64. Use the target's libc or target syscall number on the other side.
// epoll_pwait2 (441) uses the standard library's epoll_wait fallback.
s64 n_syscall(u64 n, ...) {
    va_list args;
    va_start(args, n);
    u64 a = va_arg(args, u64);
    s64 result = -1;
    if (n == 288) {
        void *ptr = va_arg(args, void *);
        void *size = va_arg(args, void *);
        int flags = va_arg(args, u64);
        result = accept4(a, ptr, size, flags);
    } else if (n == 217) {
        void *ptr = va_arg(args, void *);
        int size = va_arg(args, u64);
        result = syscall(SYS_getdents64, (int)a, ptr, size);
    } else if (n == 202) {
        int op = va_arg(args, int), value = va_arg(args, int);
        s64 *d = op == 128 ? va_arg(args, void *) : NULL;
        long ts[2] = {0};
        if (d) {
            ts[0] = d[0];
            ts[1] = d[1];
        }
        result = syscall(SYS_futex, PTR(a), op, value, d ? ts : NULL, NULL, 0);
    } else
        errno = ENOSYS;
    va_end(args);
    return result;
}
