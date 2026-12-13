# Inkmosphere from the offline kit

Check the archive's SHA-256 against a trusted release record **before**
extracting or running anything. The checks inside the kit detect damage.
They cannot establish who supplied the archive.

## Ask your coding agent

Give the agent in your existing project the location of the extracted
folder. It needs access to that folder and your project on this computer.

> Install Inkmosphere from the supplied offline kit. Follow START.md.
> Run link.py with Python 3.12 and the absolute path to this OpenCode
> project. Check the plan first. Only upgrade an intact managed link.
> Keep my settings and permissions. Check the installed version and tell
> me how to open my paper in this chat. Don't sign me in, use my
> microphone or send a prompt.

## One command from this folder

Substitute your project path. To see the plan only, add `--dry-run`.

- Linux and Apple silicon Mac — `python3 -IB link.py --project "/path/to/project"`
- Windows PowerShell — `py -3.12 -IB link.py --project "C:\path\to\project"`

The helper verifies the package set, chooses your desktop ZIP and uses
its installer. No compiler, network or administrator account is needed.
To verify without selecting a project, use `python3 -IB link.py --verify`.
The native Linux x64 ZIP also supports running the app directly without Python.

Restart OpenCode, resume the same conversation and enter `/paper`.
Hold V for a private draft. Hold Shift+V and release V first to send.
Review a proposed stroke before you keep it with Ctrl+K or dismiss it with
Esc. Use `/paper stop` to disconnect.

On Linux x64, the default package is the native desktop. Press Shift+H in
the window. For ChatGPT Desktop or Codex CLI use the installed executable
with `install --codex`. The separate `Linux-x64-Portable` archive supports
the browser edition and phone pairing.

Drawing works offline. The linked conversation needs a compatible,
already authorized coding client and an image-capable model. Use
portable/PROJECT.md for gestures and recovery, PLATFORMS.md for coverage
and limits, and REVISION.txt for the exact source commit. Android and
iOS have separate packages in assets. The source ZIP contains the full
project and all linked documentation.
