import { useRef } from 'react'

// The second click of a double click on what opens a page in place lands on
// that page, on whatever has come under it. Gives what keeps it from the page,
// for the page's onClickCapture; opened is whether a click opened it. Any other
// click starts a count of its own.
export function useDoubled(opened: boolean) {
  const doubling = useRef(opened)
  return (e: React.MouseEvent) => {
    if (e.detail < 2) doubling.current = false
    if (!doubling.current) return
    e.preventDefault()
    e.stopPropagation()
  }
}
