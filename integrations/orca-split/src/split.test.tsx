// `orca plugin test .` runs this with the runtime and the checks of the installed Orca.
import { mkdtemp, mkdir, readFile, rm, stat, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import type { JsonValue } from 'orca/host'
import { assert, mockHost, mount, mountWorker, test } from 'orca/testing'
import * as panel from './panel'
import * as main from './worker.mjs'

const SESSION = '0191aaaa-bbbb-cccc-dddd-eeeeffff0000'
const agents = [{ terminalId: 't1', title: '로그인 수정', agent: 'claude', state: 'done' as const, stateStartedAt: 1, sessionId: SESSION, task: null }]

async function offered(kind: string, agent = 'claude', refuse = false) {
  const pressed: JsonValue[] = []
  const path = await mkdtemp(join(tmpdir(), 'split-'))
  await mkdir(join(path, '.local_runtime/split'), { recursive: true })
  await writeFile(join(path, '.local_runtime/split/offer.json'), JSON.stringify({ kind, terminal: 't1', reason: '다른 일이에요.', text: '목표: 결제 화면' }))
  const host = mockHost({
    results: {
      'workspace.list': { workspaces: [{ id: 'w1', kind: 'folder', name: 'p', path, branch: null, hostId: 'local' }], truncated: false },
      'agents.list': { agents: [{ ...agents[0], agent }] },
      'notifications.show': { delivered: true },
      'agent.launch': { terminalId: 't2' }, 'terminal.create': { terminalId: 't3' }, 'terminal.focus': { focused: true }, 'terminal.sendText': { accepted: true }
    },
    // The press is answered here and given to the worker below: the kit waits for each in turn.
    requests: { choose: (input: JsonValue) => { if (refuse) throw new Error('no such agent'); pressed.push(input); return { note: null } } }
  })
  const worker = await mountWorker(main, { host })
  await worker.emit('agent.status.changed', { workspaceId: 'w', workspaceListId: 'w1', paneKey: 'k', terminalId: 't1', state: 'done', receivedAt: 1, sessionId: SESSION })
  const view = await mount(panel, { host })
  const calls = (method: string) => host.callsOf(method)
  const press = async (text: string) => {
    await view.press({ text })
    return refuse ? null : worker.request('choose', pressed.pop())
  }
  return { path, calls, press, view, async done() {
    assert.deepEqual([view.errors, view.warnings, view.refusals, worker.refusals], [[], [], [], []])
    await view.unmount()
    await rm(path, { recursive: true })
  } }
}

test('a handoff starts with the words as the person edited them', async () => {
  const { path, calls, press, view, done } = await offered('handoff')
  assert.equal(calls('notifications.show').length, 1)
  assert.equal(calls('agent.launch').length, 0)
  await assert.rejects(stat(join(path, '.local_runtime/split/offer.json')))
  await view.type({ label: '넘길 내용 (고치거나 보충할 수 있어요)' }, '\n추가: 모바일도', {})
  await view.select({ label: '새 대화를 할 AI' }, 'codex')
  assert.deepEqual(await press('새 대화로 인계'), { note: null })
  assert.deepEqual(calls('agent.launch'), [{ workspaceId: 'w1', agent: 'codex', prompt: '목표: 결제 화면\n추가: 모바일도' }])
  assert.deepEqual(calls('terminal.focus'), [{ terminalId: 't2' }])
  await view.settled()
  assert.deepEqual(view.summary(), ['EmptyState "추천이 없어요"'])
  await done()
})

test('a fork copies the conversation and hands the words over in a file', async () => {
  const { path, calls, press, view, done } = await offered('fork')
  assert.deepEqual(await press('포크'), { note: null })
  const { command } = calls('terminal.create')[0] as { command: string }
  const name = /^claude --resume 0191aaaa-bbbb-cccc-dddd-eeeeffff0000 --fork-session "Read (\.local_runtime\/split\/next-[0-9a-f-]+\.md) and do what it says\."$/.exec(command)?.[1]
  assert.equal(await readFile(join(path, name ?? ''), 'utf8'), '목표: 결제 화면')
  await done()
})

test('an AI without a fork command gets no fork button, and staying tells it to go on', async () => {
  const { calls, press, view, done } = await offered('fork', 'antigravity')
  assert.equal(view.find({ text: '포크' }), null)
  assert.deepEqual(await press('여기서 계속'), { note: null })
  assert.deepEqual(calls('terminal.sendText'), [{ terminalId: 't1', text: '나누지 말고 여기서 계속해 주세요.', enter: true }])
  await done()
})

test('a launch that fails keeps the offer and the edited words', async () => {
  const { press, view, done } = await offered('handoff', 'claude', true)
  await view.type({ label: '넘길 내용 (고치거나 보충할 수 있어요)' }, '고친 글', { replace: true })
  await press('새 대화로 인계')
  assert.equal(view.valueOf({ label: '넘길 내용 (고치거나 보충할 수 있어요)' }), '고친 글')
  assert.ok(view.find({ text: '시작하지 못했어요. no such agent' }))
  await done()
})
