export function createOriginalSearch(find, show) {
  return async function search(text) {
    const query = text.trim()
    if (!query) {
      show([])
      return
    }
    const matches = await find(query)
    show(matches)
  }
}
