// 32-bit native CRT bindings for the LP64 words in Blood 0.0.20 IR.
// No state from a paper, microphone or conversation passes through a global.
#include <errno.h>
#include <limits.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint64_t u64;
typedef int64_t s64;
typedef uint32_t u32;
_Static_assert(sizeof(void *) == 4, "32-bit platform glue only");
#define WIDE(p) ((u64)(uintptr_t)(p))
#define PTR(p) ((void *)(uintptr_t)(p))
extern int n_main(int argc, u64 *argv, u64 *envp);

u64 n_strlen(const char *s) { return strlen(s); }
int n_memcmp(const void *a, const void *b, u64 n) { return memcmp(a, b, n); }
void *n_memchr(const void *p, int ch, u64 n) { return memchr(p, ch, n); }
void *n_malloc(u64 n) { return n > PTRDIFF_MAX ? NULL : malloc(n); }
u64 n_realloc(u64 p, u64 n) { return n > PTRDIFF_MAX ? 0 : WIDE(realloc(PTR(p), n)); }
u64 n_calloc(u64 n, u64 m) { return (n > PTRDIFF_MAX || m > PTRDIFF_MAX) ? 0 : WIDE(calloc(n, m)); }
int n_snprintf(char *p, u64 n, const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    int r = vsnprintf(p, n, fmt, ap);
    va_end(ap);
    return r;
}
static u64 *wide_array(char **p) {
    size_t count = 0;
    while (p && p[count])
        count++;
    u64 *out = calloc(count + 1, sizeof(u64));
    if (!out)
        abort();
    for (size_t i = 0; i < count; i++)
        out[i] = WIDE(p[i]);
    return out;
}
u64 *n_environ, *n_argv;
int main(int argc, char **argv, char **envp) {
    u64 *args = n_argv = wide_array(argv);
    n_environ = wide_array(envp);
    int rc = n_main(argc, args, n_environ);
    free(args);
    free(n_environ);
    return rc;
}
