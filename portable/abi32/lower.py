"""Translate the Blood 0.0.20 amd64 bootstrap IR to 32-bit LLVM modules."""

import re


def fields(s):
    # Preserve the full first word of the 23-byte small-string union.
    # The compiler also uses this triple for Vec. Pointer-to-word casts
    # for that case zero-extend addresses. Field indices stay unchanged.
    def insert(m):
        key, head, ptr = m.groups()
        source = {"%wp": "%w0", "%hwp": "%h0"}.get(ptr)
        if source:
            return f"{key} = {head}, i64 {source}, 0"
        return f"{key}.wide = ptrtoint ptr {ptr} to i64\n  {key} = {head}, i64 {key}.wide, 0"

    def extract(m):
        key, head = m.groups()
        return f"{key}.wide = {head}, 0\n  {key} = inttoptr i64 {key}.wide to ptr"

    s = re.sub(
        r"%rtsp_(\d+) = inttoptr i64 ([^ ]+) to ptr\n  %rtsdp_\1 = select i1 %rtse_\1, ptr @.str_nl, ptr %rtsp_\1\n  %rtsv0_\1 = insertvalue \{ ptr, i64, i64 \} poison, ptr %rtsdp_\1, 0",
        r"%rtsdp_\1 = select i1 %rtse_\1, i64 ptrtoint (ptr @.str_nl to i64), i64 \2\n  %rtsv0_\1 = insertvalue { ptr, i64, i64 } poison, i64 %rtsdp_\1, 0",
        s,
    )
    # Blood's 23-byte inline strings use the entire pointer word for data.
    t = r"\{ ptr, i64, i64 \}"
    s = re.sub(r"(%[\w.]+) = (insertvalue " + t + r" [^,\n]+), ptr ([^,\n]+), 0", insert, s)
    s = re.sub(r"(%[\w.]+) = (extractvalue " + t + r" [^,\n]+), 0\b", extract, s)
    s = s.replace("{ ptr, i64, i64 }", "{ i64, i64, i64 }")
    # Packed constant records require an explicit high half after each relocation.
    s = re.sub(
        r"^@qconst_val_\w+ = [^\n]*constant <\{[^\n]+",
        lambda m: re.sub(r"\bptr( @[^, ]+)?,", r"ptr\1, i32 0,", m[0]).replace("ptr, i32 0,", "ptr, i32,"),
        s,
        flags=re.M,
    )
    return s


def plain(s):
    # Use the scalar functions emitted by Blood in the same translation
    # unit. x86-64 vector instructions are unavailable on these CPUs.
    for alg, variant, fallback in [
        ("sha256", "avx2|shani|dispatch", "scalar"),
        ("crc32", "ieee_dispatch|ieee_x86|x86_clmul", "ieee_sw"),
    ]:
        s = re.sub(
            r"^define internal fastcc [^@\n]*@__blood_"
            + alg
            + r"_(?:"
            + variant
            + r")[^\n]*\{\n(?:[^\n]*\n)*?\}\n",
            "",
            s,
            flags=re.M,
        )
        s = s.replace(
            "@__blood_" + alg + ("_ieee_dispatch" if alg == "crc32" else "_dispatch"),
            "@__blood_" + alg + "_" + fallback,
        )
    s = re.sub(r"^(?:attributes #[23] = .*|declare [^@\n]+@llvm\.x86.*)$", "", s, flags=re.M)
    s = re.sub(
        r"^define internal fastcc i1 @__blood_has_pclmul[^\n]*\{\n(?:[^\n]*\n)*?\}\n", "", s, flags=re.M
    )
    s = s.replace('"target-cpu"="x86-64-v3"', "")
    # Implement the x86 lane shuffle on fixed-width LLVM vectors. Top
    # bit means zero. Indexing restarts every 16 bytes.
    for n, name in [(16, "@llvm.x86.ssse3.pshuf.b.128"), (32, "@llvm.x86.avx2.pshuf.b")]:
        if name not in s:
            continue
        ty = f"<{n} x i8>"
        fn = f"@portable_shuffle{n}"
        s = s.replace(name, fn) + f"\ndefine internal {ty} {fn}({ty} %x, {ty} %y) nounwind {{\n"
        prev = "poison"
        for i in range(n):
            s += f"  %b{i} = extractelement {ty} %y, i32 {i}\n"
            s += f"  %j{i} = and i8 %b{i}, 15\n"
            s += f"  %k{i} = or i8 %j{i}, {i & 16}\n"
            s += f"  %v{i} = extractelement {ty} %x, i8 %k{i}\n"
            s += f"  %z{i} = icmp slt i8 %b{i}, 0\n"
            s += f"  %o{i} = select i1 %z{i}, i8 0, i8 %v{i}\n"
            s += f"  %w{i} = insertelement {ty} {prev}, i8 %o{i}, i32 {i}\n"
            prev = f"%w{i}"
        s += f"  ret {ty} {prev}\n}}\n"
    return s


linuxfns = """main strlen memcmp memchr posix_memalign malloc realloc calloc mprotect madvise munmap mmap getcwd readlink read write pread pwrite open openat lstat fstat fstatat ftruncate send recv sysconf getauxval dlsym getentropy poll signal sigaction sigaltstack clock_gettime nanosleep pthread_self pthread_attr_setguardsize pthread_attr_setstacksize sched_getaffinity posix_spawnp syscall freeifaddrs getifaddrs snprintf epoll_wait epoll_ctl""".split()


def lower(s, windows):
    s = plain(fields(s))
    if windows:
        from . import winwrap

        return winwrap.wrap(s)
    # Blood's crash printer decodes x86-64 ucontext and ELF headers.
    # Keep OS default signals and the compiler's ordinary bounds checks.
    s = s.replace("@environ", "@n_environ").replace(
        "br i1 %secure, label %disable, label %read_env", "br label %disable"
    )
    s = re.sub(r"@(" + "|".join(linuxfns) + r")\(", r"@n_\1(", s)
    return s
