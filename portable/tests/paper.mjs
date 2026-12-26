import {readFileSync} from "node:fs"

export const paperWasm = () => readFileSync(process.env.INK_WASM ??
  new URL("../../target/blood/paper.wasm", import.meta.url))
