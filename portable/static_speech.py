"""Use static bindings in the pinned vosk-browser worker.

The upstream Emscripten glue uses new Function for three call adapters.
Implement their conversions with closures instead so both the page and
worker can run with dynamic JavaScript evaluation disabled. No model or
WebAssembly bytes change.
"""
import base64
import re

ADAPTERS = {
    "createNamedFunction": """
function createNamedFunction(name,body) {
    function wrapped() {"use strict";return body.apply(this,arguments)}
    Object.defineProperty(wrapped,"name",{value:makeLegalFunctionName(name)})
    return wrapped
}""",
    "craftInvokerFunction": """
function craftInvokerFunction(name,types,klass,invoke,target) {
    const method=types[1]!==null && klass!==null
    const converters=types.slice(method?1:2)
    const stacked=converters.some(t=>t.destructorFunction===undefined)
    return createNamedFunction(name,function() {
        "use strict"
        if(arguments.length!==types.length-2)throwBindingError("Bad arity for "+name)
        const stack=stacked?[]:null
        const values=Array.from(arguments)
        if(method)values.unshift(this)
        const wired=converters.map((t,i)=>t.toWireType(stack,values[i]))
        const result=invoke(target,...wired)
        if(stack)runDestructors(stack)
        else converters.forEach((t,i)=>{if(t.destructorFunction)t.destructorFunction(wired[i])})
        if(types[0].name!=="void")return types[0].fromWireType(result)
    })
}""",
    "__emval_get_method_caller": """
function __emval_get_method_caller(count,ptr) {
    const [result,...types]=__emval_lookupTypes(count,ptr)
    return __emval_addMethodCaller(function(handle,name,stack,args) {
        const values=types.map(t=>{
            const value=t.readValueFromPointer(args)
            args+=t.argPackAdvance
            return value
        })
        const value=handle[name](...values)
        types.forEach((t,i)=>{if(t.deleteObject)t.deleteObject(values[i])})
        if(!result.isVoid)return result.toWireType(stack,value)
    })
}""",
}


def static_worker(script):
    start = script.index(b"createBase64WorkerFactory('") + len(b"createBase64WorkerFactory('")
    end = script.index(b"'", start)
    worker = base64.b64decode(script[start:end], validate=True).decode()
    for name, replacement in ADAPTERS.items():
        a = worker.index("function " + name + "(")
        marker = "}var emval_free_list" if name == "createNamedFunction" else "}function "
        b = worker.index(marker, a)
        worker = worker[:a] + replacement.strip() + worker[b+1:]
    # A verified model already ships next to the app. Use the worker's
    # memory filesystem without mirroring a second copy into IndexedDB.
    mount = "this.Vosk.FS.mount(this.Vosk.IDBFS, {}, storagePath);"
    if worker.count(mount) != 1:
        raise ValueError("Unexpected model cache setup")
    worker = worker.replace(mount, "")
    if re.search(r"new Function\(|new_\(Function,|\beval\(", worker):
        raise ValueError("Unexpected dynamic speech binding")
    return script[:start] + base64.b64encode(worker.encode()) + script[end:]
