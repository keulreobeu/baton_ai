// Finds the offer an AI left in its workspace, tells the person, and starts what they press.
// Nothing starts by itself: every launch comes from a press in the panel.
import { randomUUID } from 'node:crypto'
import { lstat, readFile, realpath, unlink, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import { forkCommand, MAX_TEXT } from './shared.mjs'

/** @typedef {import('./shared.mjs').Offer} Offer @typedef {import('./shared.mjs').Choice} Choice */

const FOLDER = ['.local_runtime', 'split']
const MAX_BYTES = 64 * 1024
const MAX_OFFERS = 10

/** The folder for offers, or null when it is missing or a link leads out of the workspace.
 * @param {string} path */
async function folderOf(path) {
  try {
    const folder = join(path, ...FOLDER)
    return (await realpath(folder)) === join(await realpath(path), ...FOLDER) ? folder : null
  } catch {
    return null
  }
}

/** @param {string} source */
function parse(source) {
  let value
  try {
    value = JSON.parse(source.replace(/^\uFEFF/, ''))
  } catch {
    return null
  }
  if (typeof value !== 'object' || value === null) return null
  const { kind, reason, text, terminal } = value
  if ((kind !== 'handoff' && kind !== 'fork') || typeof reason !== 'string' || !reason.trim() || typeof terminal !== 'string') return null
  return { kind, reason: reason.trim().slice(0, 500), text: typeof text === 'string' ? text.trim() : '', terminal }
}

/** @param {import('orca/worker').OrcaWorkerApi} orca */
export default function activate(orca) {
  /** @returns {Promise<Offer[]>} */
  const offers = async () => /** @type {any} */ ((await orca.storage.get('offers')) ?? [])
  /** @param {Offer[]} next */
  const save = (next) => orca.storage.set('offers', next)
  // One at a time: two events must not read the same file or overwrite each other's list.
  /** @type {Promise<unknown>} */
  let turn = Promise.resolve()
  /** @template T @param {() => Promise<T>} work @returns {Promise<T>} */
  const inTurn = (work) => {
    const mine = turn.then(work)
    turn = mine.catch(() => {})
    return mine
  }

  /** @param {import('orca/worker').PluginEvents['agent.status.changed']} event */
  async function collect(event) {
    const workspaceId = event.workspaceListId
    if (event.state === 'working' || !workspaceId) return
    const { workspaces } = await orca.host.call('workspace.list')
    const workspace = workspaces.find((row) => row.id === workspaceId)
    // A path on another machine could also exist on this one.
    if (!workspace || (workspace.hostId !== null && workspace.hostId !== 'local')) return
    const { path } = workspace
    const folder = await folderOf(path)
    if (!folder) return
    const file = join(folder, 'offer.json')
    const found = await lstat(file).catch(() => null)
    if (!found?.isFile()) return
    const written = found.size <= MAX_BYTES ? parse(await readFile(file, 'utf8')) : null
    const { agents } = await orca.host.call('agents.list', { workspaceId })
    const mine = written !== null && written.terminal === event.terminalId
    // Another AI of this workspace left it: its own event picks it up. An event can also come without its terminal.
    if (written && !mine && (!event.terminalId || agents.some((row) => row.terminalId === written.terminal))) return
    await unlink(file)
    if (!written) return orca.log('offer.json was too long or not an offer, so it was dropped')
    // Never given to the conversation that happened to stop next: its buttons would fork or write to the wrong one.
    if (!mine) return orca.log('the conversation that made an offer is gone, so it was dropped')
    const from = agents.find((row) => row.terminalId === event.terminalId)
    if (from?.task) return orca.log('an AI with a dispatched task made an offer, so it was dropped')
    /** @type {Offer} */
    const offer = {
      id: randomUUID(), kind: written.kind, reason: written.reason, text: written.text.slice(0, MAX_TEXT), cut: written.text.length > MAX_TEXT,
      agent: from?.agent ?? 'claude', title: from?.title ?? event.title ?? '', workspaceId, path,
      terminalId: written.terminal, sessionId: event.sessionId ?? from?.sessionId ?? null, at: Date.now()
    }
    // A newer offer of the same conversation replaces the older one.
    const others = (await offers()).filter((row) => row.terminalId !== offer.terminalId)
    await save([offer, ...others].slice(0, MAX_OFFERS))
    await orca.host.call('notifications.show', {
      title: offer.kind === 'fork' ? '대화를 포크하는 게 좋겠어요' : '새 대화로 넘기는 게 좋겠어요',
      body: `${offer.reason.slice(0, 150)}\n오른쪽 '대화 나누기' 패널에서 고치고 시작할 수 있어요.`
    })
  }

  /** Starts the new conversation and answers its terminal.
   * @param {Offer} offer @param {Choice} choice */
  async function start(offer, choice) {
    const text = choice.text.trim()
    // The words also stay in a file. A fork reads them there, because a command line would take quotes and line
    // breaks as its own. A handoff keeps them in case the new AI stops at a question before it takes them.
    const folder = text ? await folderOf(offer.path) : null
    const name = `next-${offer.id}.md`
    if (folder) await writeFile(join(folder, name), text, 'utf8')
    if (choice.action === 'handoff') {
      if (!text) throw new Error('넘길 내용을 적어 주세요.')
      return (await orca.host.call('agent.launch', { workspaceId: offer.workspaceId, agent: choice.agent, prompt: text })).terminalId
    }
    let run = forkCommand(offer)
    if (!run) throw new Error('이 대화는 버튼으로 포크할 수 없어요. 대화창에 포크 명령을 입력해 주세요.')
    if (text) {
      if (!folder) throw new Error('.local_runtime/split 폴더를 찾지 못했어요.')
      run += ` "Read ${FOLDER.join('/')}/${name} and do what it says."`
    }
    return (await orca.host.call('terminal.create', { workspaceId: offer.workspaceId, title: '포크', command: run })).terminalId
  }

  orca.events.on('agent.status.changed', (event) =>
    inTurn(() => collect(event)).catch((error) => orca.log(`offer: ${String(error)}`))
  )

  orca.panels.handle('choose', (input) =>
    inTurn(async () => {
      const choice = /** @type {Choice} */ (/** @type {unknown} */ (input))
      const offer = (await offers()).find((row) => row.id === choice.id)
      if (!offer) return { note: '이미 처리한 추천이에요.' }
      /** @type {string | null} */
      let note = null
      if (choice.action === 'stay') {
        const told = offer.terminalId
          ? await orca.host.call('terminal.sendText', { terminalId: offer.terminalId, text: '나누지 말고 여기서 계속해 주세요.', enter: true }).catch(() => null)
          : null
        if (!told?.accepted) note = '대화창에 "여기서 계속"이라고 적어 주세요.'
      } else {
        const terminalId = await start(offer, choice)
        // The new conversation already runs, so a failure to show it must not offer it again.
        await orca.host.call('terminal.focus', { terminalId }).catch(() => { note = '새 대화를 시작했어요. 새 탭을 열어 확인해 주세요.' })
      }
      await save((await offers()).filter((row) => row.id !== offer.id))
      return { note }
    })
  )
}
