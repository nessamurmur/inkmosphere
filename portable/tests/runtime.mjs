import {initialize} from "../web/runtime.js"
import {paperWasm} from "./paper.mjs"

initialize(new WebAssembly.Instance(new WebAssembly.Module(paperWasm())).exports)
