import { describe, expect, it } from 'vitest'
import type { Doc } from './api'
import { isSure, planFolders } from './plan'

const doc = (id: number, destination: string | null, more: Partial<Doc> = {}) =>
  ({ id, destination, confidence: 0.9, classified_by: 'rules', subject_color: null, ...more }) as Doc

describe('planFolders', () => {
  it('groups files by the folder they go to: semesters in order, "General" and "Unsorted" last', () => {
    const folders = planFolders([
      doc(1, 'General/Mathematics/Notes/Formulas.pdf'),
      doc(2, 'Sem 10/Robotics/Notes/a.pdf'),
      doc(3, 'Sem 4/Unsorted/Notes/b.pdf'),
      doc(4, 'Sem 4/Operating Systems/Notes/c.pdf', { subject_color: '#0ea5e9' }),
      doc(5, 'Sem 4/Databases/Lab/d.pdf'),
      doc(6, 'Sem 4/Operating Systems/Lab/e.pdf'),
    ])
    expect(folders.map((f) => f.key)).toEqual([
      'Sem 4/Databases',
      'Sem 4/Operating Systems',
      'Sem 4/Unsorted',
      'Sem 10/Robotics',
      'General/Mathematics',
    ])
    expect(folders[1]).toMatchObject({ semester: 'Sem 4', name: 'Operating Systems', color: '#0ea5e9' })
    expect(folders[1].docs.map((d) => d.id)).toEqual([6, 4]) // by kind: Lab, then Notes
  })

  it('puts Module 2 before Module 10', () => {
    const [folder] = planFolders([
      doc(1, 'Sem 4/OS/Notes/Module 10.pdf'),
      doc(2, 'Sem 4/OS/Notes/Module 2.pdf'),
    ])
    expect(folder.docs.map((d) => d.id)).toEqual([2, 1])
  })

  it('keeps a notice, which belongs to no subject, under its own folder', () => {
    expect(planFolders([doc(1, 'Sem 4/Notices/Exam Fee.pdf')])[0]).toMatchObject({ name: 'Notices' })
  })

  it('copes with a file that has no place yet', () => {
    expect(planFolders([doc(1, null)])[0].key).toBe('General/Unsorted')
  })
})

describe('isSure', () => {
  it('counts what the student said, and what Kubo is sure of', () => {
    expect(isSure(doc(1, 'a/b/c', { confidence: 0.6 }))).toBe(true)
    expect(isSure(doc(1, 'a/b/c', { confidence: 0.59 }))).toBe(false)
    expect(isSure(doc(1, 'a/b/c', { confidence: 0.2, classified_by: 'you' }))).toBe(true)
  })
})
