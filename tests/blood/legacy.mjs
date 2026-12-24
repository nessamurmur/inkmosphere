// The archived 119eba2 binary implements the pre-Blood Wasm ABI.
export async function legacy(bytes) {
  const {instance} = await WebAssembly.instantiate(bytes)
  const {memory,input,output,run} = instance.exports
  const encoder = new TextEncoder(), decoder = new TextDecoder()
  return command => {
    const bytes = encoder.encode(JSON.stringify(command))
    const start = input(bytes.length)
    new Uint8Array(memory.buffer,start,bytes.length).set(bytes)
    const length = run()
    const answer = JSON.parse(decoder.decode(new Uint8Array(memory.buffer,output(),length)))
    if (answer?.error) throw Error(answer.error)
    return answer
  }
}
