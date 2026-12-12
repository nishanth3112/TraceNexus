import { useSyncExternalStore } from 'react'
import type { Session } from '@/api/types'

// The login response (contract 4.3), kept in localStorage so a reload stays signed in.
const KEY = 'tracenexus.session'
const listeners = new Set<() => void>()

function read(): Session | null {
  try {
    const raw = localStorage.getItem(KEY)
    if (!raw) return null
    const session = JSON.parse(raw) as Session
    return Date.parse(session.expires_at) > Date.now() ? session : null
  } catch {
    return null
  }
}

let current = read()

function emit() {
  listeners.forEach((listener) => listener())
}

export function getSession(): Session | null {
  if (current && Date.parse(current.expires_at) <= Date.now()) clearSession()
  return current
}

export function setSession(session: Session) {
  localStorage.setItem(KEY, JSON.stringify(session))
  current = session
  emit()
}

export function clearSession() {
  localStorage.removeItem(KEY)
  current = null
  emit()
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export function useSession(): Session | null {
  return useSyncExternalStore(subscribe, getSession)
}
