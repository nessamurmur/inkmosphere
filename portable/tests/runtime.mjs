import {readFileSync} from "node:fs"
import {initialize} from "../web/runtime.js"

const path = process.env.INK_WASM ?? new URL("../../target/blood/paper.wasm", import.meta.url)
const module = new WebAssembly.Module(readFileSync(path))
initialize(new WebAssembly.Instance(module).exports)
