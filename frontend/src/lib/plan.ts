// The plan as the folders it will make, so eighty files can be checked at a glance:
// a semester, a subject in it, then the files that go there.

import type { Doc } from './api'
import { GENERAL, UNSORTED } from './fileRows'

/** From here on Kubo is sure enough not to ask (the backend's SURE). */
export const SURE = 0.6

export const isSure = (d: Doc) => d.classified_by === 'you' || d.confidence >= SURE

export type PlanFolder = {
  /** "Sem 4/Database Management Systems" */
  key: string
  semester: string
  name: string
  color: string | null
  docs: Doc[]
}

/** Sem 1, Sem 2, ... then "General", for files that don't say when. */
const semesterOrder = (semester: string) => Number(/^Sem (\d+)$/.exec(semester)?.[1] ?? 99)

export function planFolders(plan: Doc[]): PlanFolder[] {
  const folders = new Map<string, PlanFolder>()
  for (const doc of plan) {
    const [semester, name] = (doc.destination || `${GENERAL}/${UNSORTED}`).split('/')
    const key = `${semester}/${name}`
    const folder = folders.get(key) ?? { key, semester, name, color: doc.subject_color, docs: [] }
    folder.docs.push(doc)
    folders.set(key, folder)
  }
  for (const folder of folders.values()) {
    folder.docs.sort((a, b) => (a.destination ?? '').localeCompare(b.destination ?? '', undefined, { numeric: true }))
  }
  return [...folders.values()].sort(
    (a, b) =>
      semesterOrder(a.semester) - semesterOrder(b.semester) ||
      Number(a.name === UNSORTED) - Number(b.name === UNSORTED) ||
      a.name.localeCompare(b.name),
  )
}
