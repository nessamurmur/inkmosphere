// The two implementations are included from examples/search by build.py.
// Resolve promises in a known order for the replay. Typing works too.
function gardenSearch() {
  const field = $("#query")
  const clear = $("#clear-query")
  const status = $("#query-status")
  const plants = $("#plants")
  const outcome = $("#outcome")
  const repeat = $("#repeat")
  const catalog = [
    ["Wild rose", "Rosa canina", "rose"],
    ["Moss rose", "Rosa × centifolia", "rose"],
    ["Rosemary", "Salvia rosmarinus", "rosemary"]
  ]
  let search, cancel, replaying = false
  function show(matches) {
    plants.replaceChildren()
    if (matches.query) {
      const count = matches.length
      status.textContent = count + (count === 1 ? " result" : " results") + " for “" + matches.query + "”"
    } else {
      status.textContent = "Search cleared"
    }
    for (const [name, latin, icon] of matches) {
      const row = document.createElement("li")
      row.innerHTML = '<svg width="34" height="34" aria-hidden="true"><use href="#' + icon +
        '"/></svg><span>' + name + '</span><small>' + latin + '</small>'
      plants.append(row)
    }
  }
  function find(query) {
    const matches = catalog.filter(([name]) => name.toLowerCase().includes(query.toLowerCase()))
    matches.query = query
    return matches
  }
  function value(text) {
    field.value = text
    clear.hidden = !text
  }
  function selectVersion(fixed) {
    cancel?.abort()
    cancel = new AbortController()
    replaying = false
    $("#before").setAttribute("aria-pressed", String(!fixed))
    $("#after").setAttribute("aria-pressed", String(fixed))
    repeat.querySelector("span").textContent = "Run example"
    value("")
    plants.replaceChildren()
    status.textContent = "Search for “rose”, then “rosemary”."
    outcome.textContent = "Local example · Simulated delay"
    // A new run owns a new search field, isolated from earlier runs.
    const signal = cancel.signal
    let interaction = 0
    const run = (fixed ? createSearch : createOriginalSearch)(async query => {
      const started = interaction
      const slow = query.toLowerCase() === "rose"
      if (slow) outcome.textContent = "Waiting for “rose”…"
      await new Promise(resolve => setTimeout(resolve, slow ? 4200 : 340))
      if (slow && !signal.aborted) {
        outcome.textContent = started === interaction ? "Search complete" :
          fixed ? "Late result ignored" : "Late result displayed"
      }
      return find(query)
    }, matches => { if (!signal.aborted) show(matches) })
    search = text => {
      interaction++
      return run(text)
    }
  }
  function fixed() { return $("#after").getAttribute("aria-pressed") === "true" }
  async function replay(version) {
    selectVersion(version)
    const signal = cancel.signal
    replaying = true
    repeat.querySelector("span").textContent = "Restart"
    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches
    for (const word of ["rose", "rosemary"]) {
      if (!reduce) {
        for (const char of word.slice(field.value.length)) {
          if (!replaying || signal.aborted) return
          value(field.value + char)
          await new Promise(resolve => setTimeout(resolve, 95))
        }
      }
      if (!replaying || signal.aborted) return
      value(word)
      void search(word)
      if (word === "rose") await new Promise(resolve => setTimeout(resolve, 720))
    }
    if (signal.aborted || !replaying) return
    replaying = false
    repeat.querySelector("span").textContent = "Run again"
  }
  function type() {
    replaying = false
    repeat.querySelector("span").textContent = "Run example"
    if (outcome.textContent !== "Waiting for “rose”…") outcome.textContent = "Local example · Simulated delay"
    clear.hidden = !field.value
    void search(field.value)
  }
  field.addEventListener("input", type)
  clear.addEventListener("click", () => {
    value("")
    type()
    field.focus({preventScroll: true})
  })
  repeat.addEventListener("click", () => replay(fixed()))
  $("#before").addEventListener("click", () => selectVersion(false))
  $("#after").addEventListener("click", () => selectVersion(true))
  selectVersion(false)
}
gardenSearch()
