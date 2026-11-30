import { useEffect, useState } from 'react'
import { loadName, onName, saveName } from './prefs'

/** Your name, shared live between Settings, the sidebar and Home. */
export function useName(): [string, (name: string) => void] {
  const [name, setName] = useState(loadName)
  useEffect(() => onName(setName), [])
  return [name, saveName]
}
