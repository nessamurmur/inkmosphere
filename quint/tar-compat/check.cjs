const assert = require("node:assert/strict")
const { createHash } = require("node:crypto")
const fs = require("node:fs")
const { tmpdir } = require("node:os")
const { join } = require("node:path")
const test = require("node:test")
const { downloadAndUnpack } = require("@informalsystems/quint/dist/src/download.js")
const tar = require("node-tar")

test("Quint checks the checksum before unpacking a release archive", async (t) => {
  const cwd = fs.mkdtempSync(join(tmpdir(), "quint-download-"))
  t.after(() => fs.rmSync(cwd, { recursive: true, force: true }))
  fs.writeFileSync(join(cwd, "tool"), "fixture")
  const archive = await new Response(tar.create({ cwd, gzip: true }, ["tool"])).bytes()
  t.mock.method(globalThis, "fetch", async () => new Response(archive))

  const url = "https://example.invalid/tool.tar.gz"
  const dest = join(cwd, "installed")
  const rejected = await downloadAndUnpack(url, dest, "tool", "0".repeat(64))
  assert.ok(rejected.isLeft())
  assert.match(rejected.value, /Checksum mismatch/)
  assert.ok(!fs.existsSync(join(dest, "tool")))

  const digest = createHash("sha256").update(archive).digest("hex")
  const installed = await downloadAndUnpack(url, dest, "tool", digest)
  assert.ok(installed.isRight(), installed.value)
  assert.equal(fs.readFileSync(join(dest, "tool"), "utf8"), "fixture")
})
