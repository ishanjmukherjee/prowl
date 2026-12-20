import filed from './disciplines.json'

// The disciplines projects are filed under, area by area: the backend's list
// (pipeline.disciplines), which checks this copy against its own.
type Discipline = { id: string; label: string; area: string }
const DISCIPLINES: Discipline[] = (filed as string[][]).map(([id, label, area]) => ({ id, label, area }))
export const DISCIPLINE = new Map(DISCIPLINES.map((d) => [d.id, d]))
export const AREAS = [...new Set(DISCIPLINES.map((d) => d.area))]
// The ids of each area's disciplines, and each area by its name in a link,
// which the backend spells the same way (pipeline.disciplines).
export const MEMBERS = new Map(AREAS.map((area) => [area, DISCIPLINES.filter((d) => d.area === area).map((d) => d.id)]))
export const areaSlug = (area: string) => area.toLowerCase().replace(/[^a-z]+/g, '-')
export const AREA = new Map(AREAS.map((area) => [areaSlug(area), area]))

// What is chosen, as the chips that say it: an area whose disciplines are
// all chosen is one chip under its name, and any other discipline its own.
// They are in the order chosen, an area where the first of its was.
type Choice = { key: string; label: string; area: string | null; ids: string[] }
export function choices(chosen: string[]): Choice[] {
  const out: Choice[] = []
  const whole = new Set<string>()
  for (const id of chosen) {
    const { label, area } = DISCIPLINE.get(id)!
    const ids = MEMBERS.get(area)!
    if (!ids.every((d) => chosen.includes(d))) out.push({ key: id, label, area: null, ids: [id] })
    else if (!whole.has(area)) {
      whole.add(area)
      out.push({ key: `area ${area}`, label: area, area, ids })
    }
  }
  return out
}
const OFFERED = 12 // the most disciplines the row offers beside those chosen

// The disciplines the row offers beside those chosen: the likeliest for the
// search, as the backend orders them. With no query no result says which are
// likely, and that order is of size, so the row takes the largest discipline
// of each area before the second largest of any, to show the range of the
// index.
export function offers(offered: string[], chosen: string[], browsing: boolean) {
  let rest = offered.filter((d) => DISCIPLINE.has(d))
  if (browsing) {
    const met = new Map<string, number>()
    const turns = rest.map((d, i) => {
      const area = DISCIPLINE.get(d)!.area
      const turn = met.get(area) ?? 0
      met.set(area, turn + 1)
      return { d, turn, i }
    })
    rest = turns.sort((a, b) => a.turn - b.turn || a.i - b.i).map((x) => x.d)
  }
  return rest.filter((d) => !chosen.includes(d)).slice(0, OFFERED)
}
