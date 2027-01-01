// What the worker and the panel both know.

/** An offer as the worker stores it and the panel shows it.
 * @typedef {{ id: string, kind: 'handoff' | 'fork', reason: string, text: string, cut: boolean, agent: string, title: string,
 *   workspaceId: string, path: string, terminalId: string | null, sessionId: string | null, at: number }} Offer */
/** What the person pressed, with the words as they edited them.
 * @typedef {{ id: string, action: 'handoff' | 'fork' | 'stay', text: string, agent: string }} Choice */

export const MAX_TEXT = 5000

const SESSION = /^[A-Za-z0-9][A-Za-z0-9_-]{7,127}$/

/** The command that copies a conversation into a new terminal, or null when this AI has none.
 * @param {{ agent: string, sessionId: string | null }} offer @returns {string | null} */
export function forkCommand({ agent, sessionId }) {
  if (!sessionId || !SESSION.test(sessionId)) return null
  if (agent === 'claude') return `claude --resume ${sessionId} --fork-session`
  if (agent === 'codex') return `codex fork ${sessionId}`
  return null
}
