#include "llvm/IR/LegacyPassManager.h"
#include "llvm/IR/Module.h"
#include "llvm/IR/Verifier.h"
#include "llvm/IRReader/IRReader.h"
#include "llvm/MC/TargetRegistry.h"
#include "llvm/Support/FileSystem.h"
#include "llvm/Support/SourceMgr.h"
#include "llvm/Support/TargetSelect.h"
#include "llvm/Target/TargetMachine.h"
using namespace llvm;
int main(int argc, char **argv) {
    if (argc != 6)
        return 2;
    InitializeAllTargets();
    InitializeAllTargetMCs();
    InitializeAllAsmPrinters();
    InitializeAllAsmParsers();
    LLVMContext ctx;
    SMDiagnostic diag;
    auto m = parseIRFile(argv[4], diag, ctx);
    if (!m) {
        diag.print(argv[0], errs());
        return 1;
    }
    auto triple = std::string(argv[1]);
    std::string err;
    auto t = TargetRegistry::lookupTarget(triple, err);
    if (!t) {
        errs() << err << "\n";
        return 1;
    }
    TargetOptions opts;
    opts.FunctionSections = true;
    opts.DataSections = true;
    auto tm = std::unique_ptr<TargetMachine>(t->createTargetMachine(
        triple, argv[2], argv[3], opts, Reloc::PIC_, std::nullopt, CodeGenOptLevel::Default));
    m->setTargetTriple(triple);
    // Unlike Clang, preserve 8-byte alignment of words and doubles on i686 Linux.
    m->setDataLayout(tm->createDataLayout().getStringRepresentation() + "-p:32:32-i64:64-f64:64");
    if (verifyModule(*m, &errs()))
        return 1;
    std::error_code ec;
    raw_fd_ostream os(argv[5], ec, sys::fs::OF_None);
    if (ec) {
        errs() << ec.message() << "\n";
        return 1;
    }
    legacy::PassManager pm;
    if (tm->addPassesToEmitFile(pm, os, nullptr, CodeGenFileType::ObjectFile))
        return 1;
    pm.run(*m);
    return 0;
}
