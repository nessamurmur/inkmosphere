# 32-bit host support

Blood 0.0.20 supplies Linux and Windows code generation profiles for 64-bit
CPUs. The 32-bit desktop packages use the same Blood entry point, engine,
storage, HTTP server, MCP client and installer. These files supply the missing
machine and C runtime interfaces at build time. No editor behavior lives here.

* `lower.py` retargets the Linux or Windows x64 IR. It preserves Blood's
  eight-byte runtime words, including all 23 inline string bytes, scalarizes
  unavailable CPU intrinsics and redirects size-sensitive host imports.
* `emit.cc` drives LLVM 19 on the resulting 32-bit modules with the required
  alignment. `__init__.py` invokes it and the platform linker. This helper runs
  only on the build machine.
* `common.h`, `linux.c`, `windows.c` and `winwrap.py` marshal process
  arguments, handles, flags and records across the glibc and Win32 boundaries.
  The Linux runtime uses 64-bit offsets and timestamps. ARMv7 uses hard float
  and NEON. x86 requires SSE2.

Build from a 64-bit Linux machine with the pinned Blood compiler, clang,
Zig 0.15.2, a C++17 compiler and the LLVM 19 development package. Set
`LLVM_CONFIG` if the command is not named `llvm-config-19`. Run
`python3 -IB portable/build.py linux/386 linux/arm windows/386` from the
checkout. The build stops and names the text when compiler output no longer
matches a rewrite. For an ABI or toolchain update, update that rewrite and
run the programs themselves. Checking ELF and PE headers alone misses
truncation of small strings, incorrect file flags and lost save acknowledgments.

On Linux with qemu-user and a matching glibc root, for example, run

```sh
python3 -IB tests/blood/emulated.py portable/dist/Inkmosphere-Linux-ARMv7.zip \
    --sysroot /usr/arm-linux-gnueabihf
```

Pass `--desktop OUT -- --chromium PATH` plus the optional speech fixture and
MCPorter arguments from `portable/tests/desktop.py` to drive the real browser.
On Windows run `tests/blood/portable.py` on the extracted launcher and
`tests/blood/deploy.py` on its directory using Python 3.12.
