// A single search field. The caller supplies the lookup and the view.
export function createSearch(find, show) {
  let latest = 0
  return async function search(text) {
    const id = ++latest
    const query = text.trim()
    if (!query) {
      show([])
      return
    }
    const matches = await find(query)
    if (id === latest) show(matches)
  }
}
