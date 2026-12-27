import gzip
import hashlib
from http.client import IncompleteRead, RemoteDisconnected
import io
from pathlib import Path
import os
import resource
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "portable"))
from abi32 import winwrap
from abi32.lower import expect, linuxfns, lower, plain
import dependency

GOOD = b"pinned" * 5000
PIN = "9f83204239220813b83e600cc83c44c24c1038b455d7088ce6207adb2bf9b310"


class Downloads(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.path = self.folder / "model.zip"

    def get(self, *replies):
        served = [reply if isinstance(reply, Exception) else io.BytesIO(reply) for reply in replies]
        with patch.object(dependency.urllib.request, "urlopen", side_effect=served) as fetch:
            try:
                self.assertEqual(dependency.get(self.path, "https://example.test/model.zip", PIN), self.path)
            finally:
                self.fetches = fetch.call_count
        self.assertEqual(self.path.read_bytes(), GOOD)
        self.assertEqual(list(self.folder.iterdir()), [self.path])

    def test_a_good_cached_file_needs_no_network(self):
        self.path.write_bytes(GOOD)
        self.get()

    def test_a_missing_or_damaged_cached_file_is_downloaded(self):
        for cached in (None, b"", GOOD[:5000], b"earlier pin"):
            with self.subTest(cached=cached and cached[:12]):
                self.path.unlink(missing_ok=True)
                if cached is not None:
                    self.path.write_bytes(cached)
                self.get(GOOD)

    def test_a_damaged_download_is_fetched_once_more(self):
        for broken in (GOOD[:5000], IncompleteRead(GOOD[:5000])):
            with self.subTest(broken=type(broken)):
                self.path.unlink(missing_ok=True)
                self.get(broken, GOOD)
                self.assertEqual(self.fetches, 2)

    def test_two_wrong_downloads_name_the_file_and_both_digests(self):
        for cached, first in ((None, b"tampered"), (None, IncompleteRead(b"half")), (b"damaged", b"tampered")):
            with self.subTest(cached=cached, first=first):
                if cached:
                    self.path.write_bytes(cached)
                with self.assertRaises(ValueError) as refusal:
                    self.get(first, b"tampered", GOOD)
                for detail in ("model.zip", PIN, hashlib.sha256(b"tampered").hexdigest()):
                    self.assertIn(detail, str(refusal.exception))
                self.assertEqual([p.read_bytes() for p in self.folder.iterdir()], [cached] if cached else [])

    def test_a_damaged_cached_file_without_a_network_names_the_file(self):
        self.path.write_bytes(b"damaged")
        for error, reason in ((OSError("unreachable"), "unreachable"), (RemoteDisconnected("closed early"), "closed early")):
            with self.subTest(reason=reason), \
                    self.assertRaisesRegex(ValueError, f"model.zip.*https://example.test/model.zip.*{reason}"):
                self.get(error)

    def test_an_interrupted_write_leaves_no_file(self):
        soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
        resource.setrlimit(resource.RLIMIT_FSIZE, (len(GOOD) // 2, hard))
        try:
            with self.assertRaises(OSError):
                self.get(GOOD)
        finally:
            resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_a_damaged_speech_archive_is_packed_again(self):
        model, dest = self.path, self.folder / "model.tar.gz"
        with zipfile.ZipFile(model, "w") as archive:
            archive.writestr("vosk-model-small/am/final.mdl", b"speech")
        packed = "9937c817e8055893b9338e3c3a78fe44aa3d555d88b59f205ab337dfa941ac43"
        with patch.object(dependency, "SPEECH_ARCHIVE", packed):
            dependency.speech_archive(model, dest)
            good = dest.read_bytes()
            changed = good[:-60] + b"\xff" * 20 + good[-40:]
            with self.assertRaises(zlib.error):
                gzip.decompress(changed)
            for damaged in (b"", good[:40], changed, b"not an archive"):
                with self.subTest(damaged=damaged[:12]):
                    dest.write_bytes(damaged)
                    dependency.speech_archive(model, dest)
                    self.assertEqual(dest.read_bytes(), good)
        dest.unlink()
        with self.assertRaisesRegex(ValueError, f"model.tar.gz.*{dependency.SPEECH_ARCHIVE}.*{packed}"):
            dependency.speech_archive(model, dest)
        self.assertFalse(dest.exists())


class Bundler(unittest.TestCase):
    def prepare(self, version):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("dependency.py", "ios/prepare.py", "web/paper.css"):
                copy = root / "portable" / name
                copy.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / "portable" / name, copy)
            assets = root / "portable/host/assets"
            assets.mkdir(parents=True)
            (assets / "paper.wasm").write_bytes(b"module")
            (assets / "sample.json").write_text("[]")
            esbuild = root / "esbuild"
            esbuild.write_text(f'#!/bin/sh\nif [ "$1" = --version ]; then echo {version}; else echo bundled; fi\n')
            esbuild.chmod(0o755)
            result = subprocess.run([sys.executable, "-IB", root / "portable/ios/prepare.py"],
                                    env=dict(os.environ, PATH=f"{root}:{os.environ['PATH']}"),
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("bundled", (root / "portable/ios/generated/main.js").read_text())
            return result.stderr

    def test_the_expected_esbuild_is_quiet(self):
        self.assertEqual(self.prepare("0.25.12"), "")

    def test_another_esbuild_only_prints_a_warning(self):
        warning = self.prepare("0.21.5")
        self.assertIn("0.21.5", warning)
        self.assertIn("0.25.12", warning)


SHARED = """
@qconst_val_1 = hidden constant <{ ptr, [16 x i8] }> <{ ptr @.text, [16 x i8] zeroinitializer }>, align 8
declare <4 x i32> @llvm.x86.sha256msg1(<4 x i32>, <4 x i32>) nounwind
declare i64 @strtoll(ptr, ptr, i32) nounwind
declare fastcc i64 @blood$std.rt.buf_alloc(i64, i64)
declare hidden fastcc { i64, i64 } @qfnthunk_3046bd77(ptr, ptr, i1, ptr) alwaysinline #0
define internal fastcc void @__blood_sha256_dispatch(ptr %state) #0 {
  ret void
}
define internal fastcc void @__blood_sha256_shani(ptr %state) #2 {
  ret void
}
define internal fastcc void @__blood_sha256_avx2(ptr %state) #2 {
  ret void
}
define internal fastcc i32 @__blood_crc32_ieee_x86(i32 %crc) #3 {
  ret i32 %crc
}
define internal fastcc i32 @__blood_crc32_x86_clmul(i32 %crc) #3 {
  ret i32 %crc
}
define internal fastcc i1 @__blood_has_pclmul() #0 {
  ret i1 true
}
define void @text(i64 %w0, i64 %h0, i1 %rtse_1) #0 {
  %rtsp_1 = inttoptr i64 %w0 to ptr
  %rtsdp_1 = select i1 %rtse_1, ptr @.str_nl, ptr %rtsp_1
  %rtsv0_1 = insertvalue { ptr, i64, i64 } poison, ptr %rtsdp_1, 0
  %wp = inttoptr i64 %w0 to ptr
  %s0 = insertvalue { ptr, i64, i64 } poison, ptr %wp, 0
  %hwp = inttoptr i64 %h0 to ptr
  %hs0 = insertvalue { ptr, i64, i64 } poison, ptr %hwp, 0
  call void @lockdep_dispatch(ptr @__blood_cpuid_shani)
  ret void
}
attributes #0 = { nounwind "target-cpu"="x86-64-v3" }
attributes #2 = { nounwind "target-cpu"="x86-64-v3" "target-features"="+sha,+ssse3" }
attributes #3 = { nounwind "target-cpu"="x86-64-v3" "target-features"="+pclmul" }
"""


def calls(names):
    return "define void @calls() {\n" + "".join(f"  call i32 @{name}(i32 0)\n" for name in names) + "  ret void\n}\n"


LINUX = SHARED + calls(linuxfns) + """
@environ = external global ptr
declare i64 @read(i32, ptr, i64) nounwind
define void @start(i32 %f, ptr %b, i64 %n) #0 {
  %got = call i64 @read(i32 %f, ptr %b, i64 %n)
  %env = load volatile ptr, ptr @environ, align 8
  br i1 %secure, label %disable, label %read_env
}
"""
WINDOWS = SHARED + calls(winwrap.CRT + winwrap.SPECIAL + winwrap.SOCKETS) + """
declare ptr @VirtualAlloc(ptr, i64, i32, i32) nounwind
declare i32 @SetFilePointerEx(ptr, i64, ptr, i32) nounwind
declare i32 @ReadFile(ptr, ptr, i32, ptr, ptr) nounwind
declare i32 @send(ptr, ptr, i32, i32) nounwind
declare i32 @memcmp(ptr, ptr, i64) nounwind
define void @start(ptr %f, ptr %b, i32 %n) #0 {
  %got = call i32 @ReadFile(ptr %f, ptr %b, i32 %n, ptr null, ptr null)
  br i1 %has_env, label %chk0, label %install
}
!0 = !{!"/alternatename:blood_restore_abnormal_exit=__blood_default_blood_restore_abnormal_exit"}
"""
RESPELLED = [
    ('"target-cpu"="x86-64-v3"', '"target-cpu"="x86-64-v4"', '"target-cpu"="x86-64-v4"'),
    ("#2 = {", "#4 = {", '"target-features"="+sha,+ssse3"'),
    ("declare <4 x i32> @llvm.x86", "declare <4 x i32>  @fn(ptr) @llvm.x86", "@llvm.x86.sha256msg1"),
    ("define internal fastcc void @__blood_sha256_shani", "define hidden void @__blood_sha256_shani", "@__blood_sha256_shani"),
    ("define internal fastcc void @__blood_sha256_avx2", "define hidden void @__blood_sha256_avx2", "@__blood_sha256_avx2"),
    ("@__blood_sha256_dispatch", "@__blood_sha256_v2_dispatch", "@__blood_sha256_v2_dispatch"),
    ("@__blood_crc32_ieee_x86", "@__blood_crc32_fold_x86", "@__blood_crc32_fold_x86"),
    ("@__blood_crc32_x86_clmul", "@__blood_crc32_fold_clmul", "@__blood_crc32_fold_clmul"),
    ("fastcc i1 @__blood_has_pclmul", "i1 @__blood_has_pclmul", "@__blood_has_pclmul"),
]
RESPELLED_32 = [
    ("{ ptr, i64, i64 } poison, ptr %wp", "{ptr, i64, i64} poison, ptr %wp", "%wp"),
    ("%s0 = insertvalue { ptr, i64, i64 }", "%s1 = load {ptr, i64, i64}, ptr %s\n  %s0 = insertvalue { ptr, i64, i64 }",
     "{ptr, i64, i64}"),
    ("ptr %hwp, 0", "ptr %high, 0", "%hwp"),
    ("%rtse_1, ptr @.str_nl", "%rtse_1, ptr @.empty", "@.str_nl"),
    ("  %wp = ", "  %rtsdp_2 = select i1 %rtse_1, ptr @.str_nl, ptr %rtsp_1\n  %wp = ", "%rtsdp_2"),
    ("@qconst_val_1", "@constant_1", "@qconst_val_"),
    ("[16 x i8] }>", "[16 x i8], ptr }>", "@qconst_val_1"),
    ("@strtoll(ptr, ptr, i32)", "@readv(i32, ptr, i64)", "@readv"),
    ("declare i64 @strtoll(ptr, ptr, i32)", "declare hidden i64 @readv(i32, ptr, i64)", "@readv"),
]
RESPELLED_LINUX = [
    ("label %disable, label %read_env", "label %off, label %read_env", "%read_env"),
    ("label %disable, label %read_env", "label %disable, label %inspect", "%read_env"),
    ("@environ", "@__environ", "@environ"),
    ("@fstat(", "@fstat64(", "@fstat("),
    ("@read(i32, ptr, i64) nounwind", "@read(i32, ptr, i64) nounwind\n@table = global ptr @read", "ptr @read"),
]
RESPELLED_WINDOWS = [
    ("@CreateFileW(", "@CreateFile2(", "@CreateFileW("),
    ("@__p___argv(", "@__p___wargv(", "@__p___argv("),
    ("@closesocket(", "@shutdown(", "@closesocket("),
    ("label %chk0, label %install", "label %check, label %install", "%has_env"),
    ("alternatename:blood", "alternatename:rt", "alternatename"),
    ("i64, i32, i32) nounwind", "i64, i32, i32) nounwind willreturn", "@VirtualAlloc"),
    ("@send(ptr, ptr, i32, i32) nounwind", "@send(ptr, ptr, i32, i32) nounwind willreturn", "@send"),
    ("i32 %n, ptr null, ptr null)", "i32 %n, ptr @ReadFile, ptr null)", "ptr @ReadFile"),
]


class CompilerOutput(unittest.TestCase):
    def rewrite(self, module, windows):
        expect(["", module], windows)
        return lower(module, windows)

    def test_known_output_is_rewritten(self):
        linux, windows = self.rewrite(LINUX, False), self.rewrite(WINDOWS, True)
        for module in (linux, windows):
            for line in ("@qconst_val_1 = hidden constant <{ ptr, i32, [16 x i8] }> <{ ptr @.text, i32 0, [16 x i8]",
                         "%rtsdp_1 = select i1 %rtse_1, i64 ptrtoint (ptr @.str_nl to i64), i64 %w0",
                         "%s0 = insertvalue { i64, i64, i64 } poison, i64 %w0, 0",
                         "%hs0 = insertvalue { i64, i64, i64 } poison, i64 %h0, 0"):
                self.assertIn(line, module)
        self.assertIn("call i64 @n_read(i32 %f", linux)
        self.assertIn("ptr @n_environ", linux)
        self.assertIn("br label %disable", linux)
        self.assertIn("call i32 @n_ReadFile(ptr %f", windows)
        self.assertIn("call x86_stdcallcc ptr @VirtualAlloc(ptr %x0, i32 %a1", windows)
        self.assertIn("br label %done", windows)

    def test_a_generic_processor_build_is_rewritten_the_same_way(self):
        for module, windows in ((LINUX, False), (WINDOWS, True)):
            self.assertEqual(self.rewrite(module.replace("x86-64-v3", "x86-64"), windows), self.rewrite(module, windows))

    def test_a_changed_spelling_stops_a_32_bit_build(self):
        for module, windows, extra in ((LINUX, False, RESPELLED_LINUX), (WINDOWS, True, RESPELLED_WINDOWS)):
            for old, new, named in (*RESPELLED, *RESPELLED_32, *extra):
                with self.subTest(windows=windows, new=new):
                    self.assertIn(old, module)
                    with self.assertRaises(ValueError) as refusal:
                        self.rewrite(module.replace(old, new), windows)
                    self.assertIn("portable/abi32", str(refusal.exception))
                    self.assertIn(named, str(refusal.exception).replace("\\", ""))

    def test_the_android_emulator_build_stops_on_a_changed_spelling(self):
        module = SHARED + "declare ptr @__errno_location() nounwind\n"
        with tempfile.TemporaryDirectory() as tmp:
            clang, source, compiled = (Path(tmp) / name for name in ("clang", "module.ll", "compiled"))
            clang.write_text(f"#!/bin/sh\ncat > '{compiled}'\n")
            clang.chmod(0o755)

            def adapt(text):
                source.write_text(text)
                compiled.unlink(missing_ok=True)
                return subprocess.run([sys.executable, "-IB", ROOT / "android/ndk-x64.py", "-c", "--", source],
                                      env=dict(os.environ, PAPER_ANDROID_CLANG=str(clang)), capture_output=True, text=True)

            self.assertEqual(adapt(module).returncode, 0)
            self.assertIn("declare ptr @__errno()", compiled.read_text())
            self.assertNotIn("target-cpu", compiled.read_text())
            for old, new, named in (*RESPELLED, ("@__errno_location()", "@__errno_location ()", "@__errno_location")):
                with self.subTest(new=new):
                    result = adapt(module.replace(old, new))
                    self.assertEqual(result.returncode, 1)
                    self.assertRegex(result.stderr, "^The Blood compiler output has changed.*portable/abi32")
                    self.assertIn(named, result.stderr)
                    self.assertFalse(compiled.exists())

    @unittest.skipUnless(shutil.which("blood"), "Blood compiler")
    def test_the_installed_compiler_still_writes_what_the_rewrites_expect(self):
        subprocess.run(["blood", "pkg", "fetch"], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        with tempfile.TemporaryDirectory() as tmp:
            def emit(target, entry):
                folder = Path(tmp) / f"{target}-{entry}"
                subprocess.run(["blood", "build", "--emit", "ir", "--target", target, entry, "-o", folder],
                               cwd=ROOT, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return [path.read_text(encoding="utf-8") for path in sorted(folder.glob("*.ll"))]

            for target in ("linux-x64", "windows-x64"):
                with self.subTest(target=target):
                    modules = emit(target, "host.main")
                    expect(modules, target == "windows-x64")
                    for module in modules:
                        lower(module, target == "windows-x64")
            for module in emit("linux-x64", "android.root"):
                plain(module)


if __name__ == "__main__":
    unittest.main()
