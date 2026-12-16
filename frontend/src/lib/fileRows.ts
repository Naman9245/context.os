// The Files list as flat rows, so only the rows on screen need drawing (a
// library can hold ten thousand files). The server sends files in order
// (semester, subject, title) a page at a time; this turns them into headings,
// the top of each subject's card, and file rows that know where a card ends.

import type { Doc, FileGroup } from './api'

export const GENERAL = 'General'
export const UNSORTED = 'Unsorted'

export type FileRow =
  | { kind: 'semester'; key: string; semester: string; first: boolean }
  | { kind: 'subject'; key: string; subject: string; color: string | null; count: number }
  | { kind: 'file'; key: string; doc: Doc; first: boolean; last: boolean }

const semesterOf = (d: { semester: string | null }) => d.semester ?? GENERAL
const subjectOf = (d: { subject: string | null }) => d.subject ?? UNSORTED

/**
 * @param complete every file of the list is loaded, so the last card can close.
 */
export function buildRows(docs: Doc[], groups: FileGroup[], complete: boolean): FileRow[] {
  const counts = new Map(groups.map((g) => [`${semesterOf(g)}\u0000${subjectOf(g)}`, g.count]))
  const rows: FileRow[] = []
  docs.forEach((doc, i) => {
    const prev = docs[i - 1]
    const next = docs[i + 1]
    const sem = semesterOf(doc)
    const subj = subjectOf(doc)
    const newSemester = !prev || semesterOf(prev) !== sem
    const newSubject = newSemester || subjectOf(prev) !== subj
    if (newSemester) {
      rows.push({ kind: 'semester', key: `s:${sem}`, semester: sem, first: rows.length === 0 })
    }
    if (newSubject) {
      rows.push({
        kind: 'subject',
        key: `g:${sem}:${subj}`,
        subject: subj,
        color: doc.subject_color,
        count: counts.get(`${sem}\u0000${subj}`) ?? 0,
      })
    }
    const last = next ? semesterOf(next) !== sem || subjectOf(next) !== subj : complete
    rows.push({ kind: 'file', key: `f:${doc.id}`, doc, first: newSubject, last })
  })
  return rows
}

/** The subjects to filter by: every subject in the library, then "Unsorted". */
export function subjectChoices(groups: FileGroup[], current: string): string[] {
  const named = new Set<string>()
  let unsorted = false
  for (const g of groups) {
    if (g.subject === null) unsorted = true
    else named.add(g.subject)
  }
  if (current && current !== UNSORTED) named.add(current)
  const out = [...named].sort((a, b) => a.localeCompare(b))
  if (unsorted || current === UNSORTED) out.push(UNSORTED)
  return out
}
