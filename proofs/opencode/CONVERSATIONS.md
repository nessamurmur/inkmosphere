# Two conversations about the code in this project

Try these with an existing coding conversation, a disposable copy of the
relevant project and a blank sheet. Keep the first constraint in the chat.
Leave the diagram out of the text prompt. The agent should ask about the
decision that changes what it will implement. Wait for the question and
answer it in your own words.

## Set up a practice project

From the source root, use Python 3.12 to create a **new** folder for each
exercise. The helper reintroduces an old bug in a disposable copy and makes
a starter drawing. The original source already contains both fixes.

```sh
python3 -B proofs/opencode/practice.py late ../late
python3 -B proofs/opencode/practice.py undo ../undo
```

Give the coding agent just the exercise's `project` directory. To start
with a sketch, use the helper's command for your edition in the extracted
app folder. Native Linux opens the file with `--chat`. The browser edition
uses `--data` with its directory. You can also start on blank paper and
draw the timeline yourself. The starter tests pass before any changes.

After discussing the bug, ask the agent to write a failing test and fix
the problem in the file named below. Inspect the diff. Run the exercise
tests and then get a fresh copy with the withheld regression tests.

```sh
python3 -B proofs/opencode/practice.py --review late ../late
python3 -B proofs/opencode/practice.py --review undo ../undo
```

Each review copies one proposed source file into a new project alongside
the reference tests. It leaves your own tests in the exercise directory.
Read the code before running the printed command in the new test directory.
To check both exercises against the included solutions without an agent,
run `python3 -B proofs/opencode/practice.py --verify` with Blood 0.0.20 and Clang.

## The second send

1. Tell the chat that two prompts may overlap. Retrying must preserve the
   original chat and five-minute deadline. Ask it to check with you before
   editing.
2. Draw a timeline. Let attempt 1 end in a cross. Below it, start attempt 2
   later, with a check mark **before** the cross. Ask what happens if the
   first one fails. Share the sheet. The agent should clarify whether the
   successful second attempt should stay usable after the late failure.
3. Circle the check mark in ordinary ink. Make a separate selection around
   the second attempt, then tell the agent to keep that one working and
   test the fix. Inspect the changes in `paper/client/binding.blood`.
   Run `blood test --engine native` in the practice project. Both completion
   orders must respect the latest submission, owner and original deadline.
4. For a visual reply, use the [MCP connection](../../portable/PROJECT.md).
   Withdraw the request and clear the region. Press L, circle only the
   second connector and dictate “Animate the arrow moving to the right.”
   Explicitly share and submit in the same chat. Check the moving preview
   before choosing Keep or dismissing it. Undo after reopening.

## A reply that got lost

1. Tell the chat that the desktop journal must still open existing drawings.
   Draw a stroke on a piece of paper with an arrow going to disk. Cross out
   the return arrow. Ask what happens when the same message arrives twice.
2. Discuss whether a late retry should bring back a stroke you have undone.
   Draw an Undo arrow next to the paper. Select that area and ask for one
   save only, a fix and tests. A retry with the original event ID, contents
   and position must leave the file untouched. A repeated ID at a different
   position must fail. New drawing must still work.
3. Inspect `paper/ink/page.blood`. Run `blood test --engine native` from
   the practice project. The regression exercises a
   second stroke, Undo, reopen, exact retry, conflicting retry and a new edit.

## Reproduce the transport part offline

Use the Linux ZIP, Android ZIP, synthetic WAVs and tools described in
[the verification guide](../../portable/VERIFY.md). Run from the source
root with a new output directory.

```sh
bash portable/tests/dialogue.sh ../Inkmosphere \
  ../Inkmosphere-Android/Inkmosphere-Android.apk ../audio ../tools ../conversations
```

To schedule the desktop WAVs on the recorder's own Web Audio clock,
place `--recorder-clock` just after `dialogue.sh` and choose another
output directory. The simulated tablet still captures the files through
MediaRecorder. Both modes check every dictated word.

For each problem, the installed OpenCode SDK starts two isolated test
histories with a local scripted provider. It receives the earlier requirement
in one chat before any ink. Browser input draws on the packaged Linux app.
The local recognizer transcribes each WAV. A deliberate keyboard shortcut
copies the request. The test uses OpenCode's real command and MCP tools.
It checks that the provider receives the earlier dialogue and the correct
images in order and that the second history is unchanged. The region must
exclude a star drawn after the first share. Retaining the earlier picture
in the chosen chat is intentional. Sharing a region cannot recall it.

A Chromium tablet simulation loads the APK resources and offers the
two captioned PNGs through a simulated chooser. Their ink pixels and
recognized words must match the desktop captures. The test reports
different transcripts instead of replacing them. Read the actual notes
and review or record again if a word changes the request.

The provider's wording and proposed motion are scripted. Testing the
original failure and solution uses the real project files separately.
Neither path establishes that a live model understood the sketch, wrote a
patch or ran a command. A live trial must inspect that conversation's
actual diff and test output. No account or physical device is used here.
