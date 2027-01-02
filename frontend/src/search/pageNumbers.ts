// The page numbers the pager shows: the current page, the pages after it in
// order, and before it page 1 and pages evenly spaced from there to the
// current one, so that any earlier page is a click or two away. Half the
// span goes to each side (the odd one after), or more to one side where the
// other runs out of pages.
//
// Past strong, the last page before those of weaker matches alone, it is among
// the earlier pages, so that the numbers show where the strong matches end: in
// place of the one nearest to it, or, where there is room for page 1 alone, of
// the last page after.
export function pageNumbers(page: number, pages: number, span: number, strong: number | null = null) {
  const half = Math.floor((span - 1) / 2)
  let after = Math.min(pages - page, span - 1 - Math.min(page - 1, half))
  let before = Math.min(page - 1, span - 1 - after)
  const held = strong !== null && strong > 1 && strong < page
  if (held && before === 1 && after > 1) {
    before++
    after--
  }
  const step = (page - 1) / before
  const earlier = Array.from({ length: before }, (_, i) => Math.round(1 + i * step))
  if (held && before > 1) earlier[Math.min(before - 1, Math.max(1, Math.round((strong - 1) / step)))] = strong
  return [...earlier, page, ...Array.from({ length: after }, (_, i) => page + 1 + i)]
}
