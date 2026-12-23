"""Compare actual Chromium-composited voice-note PNGs with the original editor."""
import argparse
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]

CHECK = """
async () => {
  const before = await import('/original.js')
  const after = await import('/engine.js')
  await after.engine()
  const source = document.createElement('canvas')
  const cmp = document.createElement('canvas')
  const c = cmp.getContext('2d',{willReadFrequently:true})
  const cases = [
    'What happens if the worker retries?',
    'Résumé · API → Worker',
    'Do not move the datastore. Return the request ID to the caller before the first attempt.',
    'Check all three connections and tell me which one has the highest chance of a timeout. '.repeat(3).trim(),
    'Start     with\\tthe first item, then  test  the queue',
    '一つの要求に対して 一度だけ実行する'
  ]
  let pairs = 0
  for (const width of [40,451,739,740,741,974,1105,1600]) {
    source.width = width
    source.height = 36
    source.getContext('2d').fillRect(5,5,7,17)
    const png = source.toDataURL().split(',')[1]
    for (const voice of cases) {
      const original = await before.imageWithNote({png,voice})
      const result = await after.imageWithNote({png,voice})
      if (original.size !== result.size ||
          !new Uint8Array(await original.arrayBuffer()).every(
             ((b) => (v,i) => v === b[i])(new Uint8Array(await result.arrayBuffer()))))
        throw Error('different caption at width ' + width + ' for ' + voice)
      pairs++
    }
  }
  const png = source.toDataURL().split(',')[1]
  if ((await after.imageWithNote({png,voice:''})).size !== atob(png).length)
    throw Error('No-note fast path changed')
  const long = await createImageBitmap(await after.imageWithNote({png,voice:'X'.repeat(160)}))
  cmp.width = long.width
  cmp.height = long.height
  c.drawImage(long,0,0)
  const right = c.getImageData(cmp.width - 24,100,24,68).data
  if (!right.every(b => b === 255)) throw Error('Caption enters right margin')
  const body = c.getImageData(36,105,cmp.width - 72,40).data
  if (!body.some(b => b < 100)) throw Error('Long word was dropped')
  return pairs
}
"""


def run(args):
    assets = ROOT/"portable/host/assets"
    routes = {"original.js": args.original/"portable/web/engine.js",
              **{name: assets/name for name in ("engine.js","runtime.js","abi.js","paper.wasm")}}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True,
                                     executable_path=args.chromium, args=["--disable-background-networking"])
        try:
            page = browser.new_page()
            origin = "https://paper.test/"
            def local(route):
                name = route.request.url.removeprefix(origin)
                if name == "":
                    route.fulfill(content_type="text/html", body="<!doctype html>")
                elif name in routes:
                    route.fulfill(path=routes[name])
                else:
                    route.abort()
            page.route("**/*", local)
            page.goto(origin)
            assert page.evaluate(CHECK) == 48
            print("PASS 48 byte-identical captions, no-note size and a long word inside both margins")
        finally:
            browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("original", type=Path)
    parser.add_argument("--chromium")
    run(parser.parse_args())
