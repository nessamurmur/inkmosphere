import re

from .lower import refuse

RESTORE = "/alternatename:blood_restore"
CRASH_GUARD = "br i1 %has_env, label %chk0, label %install"
SOCKETS = "accept bind closesocket connect getpeername getsockname getsockopt ioctlsocket listen recv send setsockopt".split()
CRT = "main strlen memcmp memchr malloc snprintf _aligned_malloc __p___argv __p__environ".split()
SPECIAL = """WSAPoll GetQueuedCompletionStatusEx UpdateProcThreadAttribute SetInformationJobObject
SetFileInformationByHandle CreateFileW LockFileEx UnlockFileEx CreateProcessW ReadFile WriteFile GetSystemInfo GetNativeSystemInfo DuplicateHandle
CreateThread FlsAlloc GetProcAddress""".split()


def wrap(s):
    s = s.replace(RESTORE, "/alternatename:_blood_restore").replace(
        "=__blood_default_blood_restore", "=___blood_default_blood_restore"
    )
    code = []
    names = CRT + SPECIAL

    def one(m):
        ret, name, params = m.groups()
        if name in SPECIAL:
            return m[0]
        if not name[0].isupper() and name not in SOCKETS:
            return m[0]
        names.append(name)
        args = params.split(", ") if params else []
        header = ", ".join(f"{v} %x{i}" for i, v in enumerate(args))
        newret = "i32" if ret == "i64" else ret
        newparams = []
        body = [f"define internal {ret} @n_{name}({header}) nounwind {{"]
        for i, a in enumerate(args):
            if a == "i64" and not (name == "SetFilePointerEx" and i == 1):
                body.append(f"  %a{i} = trunc i64 %x{i} to i32")
                newparams.append(f"i32 %a{i}")
            else:
                newparams.append(f"{a} %x{i}")
        res = "%r = " if ret != "void" else ""
        body.append(f"  {res}call x86_stdcallcc {newret} @{name}({', '.join(newparams)})")
        if ret == "i64":
            body.append("  %v = zext i32 %r to i64")
            body.append("  %bad = icmp eq i32 %r, -1")
            body.append("  %w = select i1 %bad, i64 -1, i64 %v")
            body.append("  ret i64 %w")
        elif ret == "void":
            body.append("  ret void")
        else:
            body.append(f"  ret {ret} %r")
        body.append("}")
        code.append(
            f"declare x86_stdcallcc {newret} @{name}({', '.join(x.split()[0] for x in newparams)})\n"
            + "\n".join(body)
        )
        return ""

    s = re.sub(
        r"^declare (i16|i32|i64|ptr|void) @([A-Za-z_0-9]+)\(([^()]*)\) nounwind$", one, s, flags=re.M
    )
    s = re.sub(r"@(" + "|".join(names) + r")\(", r"@n_\1(", s)
    s = s.replace(CRASH_GUARD, "br label %done")
    refuse(
        s,
        r"^declare [^\n@]*@(?:[A-Z]\w*|" + "|".join(SOCKETS) + r")\([^\n]*",
        r"\bptr @(?:[A-Z]\w*|" + "|".join(names) + r")\b",
    )
    return s + "\n" + "\n".join(code) + "\n"
