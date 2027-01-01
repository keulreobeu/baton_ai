// Shows each offer with the words to hand over. The person edits them and presses what they want.
import { atom, Button, Callout, Card, EmptyState, plugin, read, RelativeTime, Row, Select, set, Stack, Text, Textarea, update } from 'orca'
import { forkCommand, MAX_TEXT, type Choice, type Offer } from './shared.mjs'

const NAMES: Record<string, string> = { claude: 'Claude Code', codex: 'Codex', antigravity: 'Antigravity' }

const offers = atom<Offer[]>('offers', [], { persist: 'storage' })
/** What the person changed, kept while the panel is closed. */
const drafts = atom<Record<string, { text?: string; agent?: string }>>('drafts', {}, { persist: 'plugin' })
const busy = atom<string | null>(null)
const notes = atom<{ tone: 'danger' | 'neutral'; text: string } | null>(null)

const edit = (id: string, change: { text?: string; agent?: string }) => update(drafts, (all) => ({ ...all, [id]: { ...all[id], ...change } }))

async function choose(choice: Choice): Promise<void> {
  if (read(busy)) return
  set(busy, choice.id)
  set(notes, null)
  try {
    const { note } = (await plugin.request('choose', choice)) as { note: string | null }
    if (note) set(notes, { tone: 'neutral', text: note })
    update(drafts, ({ [choice.id]: _, ...rest }) => rest)
  } catch (error) {
    set(notes, { tone: 'danger', text: `시작하지 못했어요. ${error instanceof Error ? error.message : ''}` })
  } finally {
    set(busy, null)
  }
}

function OfferCard({ offer }: { offer: Offer }) {
  const draft = read(drafts)[offer.id] ?? {}
  const text = draft.text ?? offer.text
  const agent = draft.agent ?? offer.agent
  const waiting = read(busy) !== null
  const canFork = forkCommand(offer) !== null
  const press = (action: Choice['action']) => () => choose({ id: offer.id, action, text, agent })
  const names = { ...NAMES, [offer.agent]: NAMES[offer.agent] ?? offer.agent }
  return (
    <Card title={offer.kind === 'fork' ? '포크 추천' : '새 대화로 인계 추천'} description={offer.title}>
      <Stack gap="sm">
        <Text>{offer.reason}</Text>
        <Text muted size="xs"><RelativeTime at={offer.at} /></Text>
        {offer.cut ? <Callout tone="warning" title="내용이 길어 뒷부분이 잘렸어요." /> : null}
        <Textarea label="넘길 내용 (고치거나 보충할 수 있어요)" rows={12} maxLength={MAX_TEXT} value={text} disabled={waiting} onChange={(value) => edit(offer.id, { text: value })} />
        <Select label="새 대화를 할 AI" value={agent} disabled={waiting} options={Object.entries(names).map(([value, label]) => ({ value, label }))} onChange={(value) => edit(offer.id, { agent: value })} />
        <Row gap="xs" wrap>
          <Button variant={offer.kind === 'handoff' ? 'solid' : 'outline'} tone={offer.kind === 'handoff' ? 'accent' : 'neutral'} disabled={waiting || !text.trim()} onPress={press('handoff')}>새 대화로 인계</Button>
          {canFork ? <Button variant={offer.kind === 'fork' ? 'solid' : 'outline'} tone={offer.kind === 'fork' ? 'accent' : 'neutral'} disabled={waiting} onPress={press('fork')}>포크</Button> : null}
          <Button variant="ghost" disabled={waiting} onPress={press('stay')}>여기서 계속</Button>
        </Row>
        <Text muted size="xs">
          {canFork ? '포크는 지금 대화를 같은 AI로 복사해요. ' : '이 대화는 버튼으로 포크할 수 없어요. 포크하려면 대화창에 /fork를 입력해 주세요. '}
          새 대화도 같은 작업 폴더를 써요.
        </Text>
      </Stack>
    </Card>
  )
}

export default function Panel() {
  const note = read(notes)
  const list = read(offers)
  return (
    <Stack gap="md">
      {note ? <Callout tone={note.tone} title={note.text} /> : null}
      {list.length === 0
        ? <EmptyState title="추천이 없어요" description="대화 주제가 바뀌면 AI가 여기에 추천을 올려요." icon="agent" />
        : list.map((offer) => <OfferCard offer={offer} />)}
    </Stack>
  )
}
