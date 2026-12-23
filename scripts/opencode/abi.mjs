// Synchronous calls across the Blood cdylib ABI. The module owns its state.
// Reacquire each view after allocation in case WebAssembly grew its memory.
const initialized = new WeakSet()
export function session(exports, prefix) {
  const e = exports, encode = new TextEncoder(), decode = new TextDecoder("utf-8", {fatal:true})
  if (!initialized.has(e)) {
    e.__wasm_call_ctors?.()
    initialized.add(e)
  }
  let handle = e[prefix+"_new"]()
  function buffer(size, use) {
    const address = e.blood_alloc(size, 16) >>> 0
    if (!address) throw Error("Cannot allocate Inkmosphere memory")
    try { return use(address, new Uint8Array(e.memory.buffer, address, size)) }
    finally { e.blood_free(address, size) }
  }
  function call(command) {
    if (!handle) throw Error("Closed Inkmosphere session")
    const input = encode.encode(JSON.stringify(command))
    const length = buffer(input.length, (address, dest) => {
      dest.set(input)
      return e[prefix+"_run"](handle, address, input.length) >>> 0
    })
    if (!length) throw Error("Missing Inkmosphere response")
    return buffer(length, (address, src) => {
      if ((e[prefix+"_copy"](handle, address, length) >>> 0) !== length) throw Error("Incomplete Inkmosphere response")
      return JSON.parse(decode.decode(src.buffer === e.memory.buffer ? src : new Uint8Array(e.memory.buffer, address, length)))
    })
  }
  call.close = () => {
    if (handle) e[prefix+"_drop"](handle)
    handle = null
  }
  return call
}
