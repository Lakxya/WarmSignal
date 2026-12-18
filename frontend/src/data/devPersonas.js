import { ROLES } from './constants'

export const DEV_PERSONAS = Object.freeze([
  Object.freeze({
    userId: 'req-asha-01',
    token: 'dev:req-asha-01:Requester',
    role: ROLES.REQUESTER,
    group: 'Requester',
    label: 'Asha (Requester)',
    displayName: 'Asha',
    defaultRegion: 'BHOPAL',
    demoEmail: 'asha.requester@example.org',
  }),
  Object.freeze({
    userId: 'org-wrb-01',
    token: 'dev:org-wrb-01:Organisation',
    role: ROLES.ORGANISATION,
    group: 'Organisation',
    label: 'Warm Relief Bhopal (Organisation Coordinator)',
    displayName: 'Warm Relief Bhopal',
    defaultRegion: 'BHOPAL',
    demoEmail: 'coordinator.wrb@example.org',
  }),
  Object.freeze({
    userId: 'vol-rohan-01',
    token: 'dev:vol-rohan-01:Volunteer',
    role: ROLES.VOLUNTEER,
    group: 'Volunteer',
    label: 'Rohan (Volunteer)',
    displayName: 'Rohan',
    defaultRegion: 'BHOPAL',
    demoEmail: 'rohan.volunteer@example.org',
  }),
  Object.freeze({
    userId: 'vol-meera-02',
    token: 'dev:vol-meera-02:Volunteer',
    role: ROLES.VOLUNTEER,
    group: 'Volunteer',
    label: 'Meera (Volunteer)',
    displayName: 'Meera',
    defaultRegion: 'BHOPAL',
    demoEmail: 'meera.volunteer@example.org',
  }),
])

export function getDevPersonaByUserId(userId) {
  if (typeof userId !== 'string' || !userId.trim()) return null
  const normalized = userId.trim()
  return DEV_PERSONAS.find((persona) => persona.userId === normalized) ?? null
}

export function getDevPersonaByRole(role) {
  if (typeof role !== 'string' || !role.trim()) return null
  const normalized = role.trim().toUpperCase()
  return DEV_PERSONAS.find((persona) => persona.role === normalized) ?? null
}

export function getDevPersonaByEmail(email) {
  if (typeof email !== 'string' || !email.trim()) return null
  const normalized = email.trim().toLowerCase()
  return (
    DEV_PERSONAS.find(
      (persona) => typeof persona.demoEmail === 'string' && persona.demoEmail.toLowerCase() === normalized
    ) ?? null
  )
}
