import {session} from "../../scripts/opencode/abi.mjs"

let current

export function initialize(exports) {
  current = exports
}

export function service(name) {
  if (!current) throw Error("Inkmosphere is still loading")
  const call = session(current, name)
  function run(request) {
    const response = call(request)
    if (response?.error) throw Error(response.error)
    return response
  }
  run.close = call.close
  return run
}
