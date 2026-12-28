import type { WhoAmI } from './apiTypes'

// Samme to roller som mobil. Kun en visningsregel, serveren afgør adgang.
export function isHouseholdRole(role: unknown): boolean {
  return role === 'owner' || role === 'partner'
}

export function householdViewer(auth: WhoAmI | null, session?: symbol) {
  if (import.meta.env.VITE_HOUSEHOLD_SENSES !== '1' || !auth || !session || !isHouseholdRole(auth.role)) return null
  const userId = auth.canonical_user_id || auth.user_id
  return typeof userId === 'string' && userId.trim() ? { session, role: auth.role, userId } : null
}
