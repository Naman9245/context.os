import { describe, expect, it } from 'vitest'
import type { Doc, FileGroup } from './api'
import { buildRows, subjectChoices } from './fileRows'

const doc = (id: number, semester: string | null, subject: string | null): Doc => ({
  id,
  filename: `f${id}.pdf`,
  current_path: `/lib/f${id}.pdf`,
  planned_path: null,
  destination: null,
  doc_type: 'notes',
  subject_id: subject ? 1 : null,
  subject,
  subject_color: subject ? '#123456' : null,
  title: `File ${id}`,
  semester,
  confidence: 1,
  classified_by: 'rules',
  reason: null,
  left_by: null,
  extraction: 'pdf',
  error: null,
  status: 'organized',
  deadlines: [],
  updated_at: '2026-12-01T00:00:00Z',
})

const groups: FileGroup[] = [
  { semester: 'Sem 2', subject: 'CN', subject_color: '#1', count: 2 },
  { semester: 'Sem 2', subject: 'OS', subject_color: '#2', count: 1 },
  { semester: null, subject: null, subject_color: null, count: 3 },
]

describe('buildRows', () => {
  it('heads each semester and subject, and closes each card on its last file', () => {
    const rows = buildRows([doc(1, 'Sem 2', 'CN'), doc(2, 'Sem 2', 'CN'), doc(3, 'Sem 2', 'OS')], groups, true)
    expect(rows.map((r) => r.kind)).toEqual(['semester', 'subject', 'file', 'file', 'subject', 'file'])
    expect(rows[0]).toMatchObject({ semester: 'Sem 2', first: true })
    expect(rows[1]).toMatchObject({ subject: 'CN', count: 2 })
    expect(rows[2]).toMatchObject({ first: true, last: false })
    expect(rows[3]).toMatchObject({ first: false, last: true })
    expect(rows[5]).toMatchObject({ first: true, last: true })
  })

  it('names missing semesters and subjects, with counts for the whole list', () => {
    const rows = buildRows([doc(4, null, null)], groups, false)
    expect(rows[0]).toMatchObject({ kind: 'semester', semester: 'General' })
    expect(rows[1]).toMatchObject({ kind: 'subject', subject: 'Unsorted', count: 3 })
    // More of this card is still to load: it stays open.
    expect(rows[2]).toMatchObject({ kind: 'file', last: false })
  })

  it('is empty for no files', () => {
    expect(buildRows([], groups, true)).toEqual([])
  })
})

describe('subjectChoices', () => {
  it('lists named subjects in order, then Unsorted', () => {
    expect(subjectChoices(groups, '')).toEqual(['CN', 'OS', 'Unsorted'])
  })
  it('keeps the subject in the address even before files load', () => {
    expect(subjectChoices([], 'DBMS')).toEqual(['DBMS'])
    expect(subjectChoices([], 'Unsorted')).toEqual(['Unsorted'])
  })
})
