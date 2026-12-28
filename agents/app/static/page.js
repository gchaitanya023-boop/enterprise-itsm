// Everything is added as text, never as HTML. So a scanner report or an AI answer
// can never put its own code on this page.
const $ = (id) => document.getElementById(id)
let open = null // the run on the screen
let last = '' // what was drawn, so that nothing jumps while you read
let state = { ai: true, docker: false, busy: false }

function make(tag, props = {}, ...children) {
  const element = Object.assign(document.createElement(tag), props)
  element.append(...children.filter((child) => child !== null))
  return element
}

async function call(path, body) {
  const options = body && {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Agents': 'page' },
    body: JSON.stringify(body),
  }
  const response = await fetch(path, options)
  const data = await response.json()
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'That did not work')
  return data
}

function say(text, good = false) {
  $('message').className = good ? 'good' : ''
  $('message').textContent = text
  $('message').hidden = !text
}

async function press(action) {
  say('')
  try {
    await action()
  } catch (problem) {
    say(problem.message)
  }
  await refresh()
}

const time = (text) => new Date(text).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

const WORDS = { running: 'Working', waiting: 'Waiting for your answer', stopped: 'Stopped halfway' }
const plain = (word) => word.charAt(0) + word.slice(1).toLowerCase()
const describe = (run) => (run.status === 'done' ? plain(run.outcome ?? run.state?.outcome ?? 'Done') : WORDS[run.status])

function drawStatus() {
  if (state.saved_only) {
    $('status').textContent = 'Saved results of real runs. Nothing runs on this server.'
    $('start').hidden = $('code').hidden = true
    return
  }
  const sign = (name, on) => make('span', { className: on ? '' : 'off' }, `${name}: ${on ? 'running' : 'not running'}`)
  $('status').replaceChildren(sign('AI model', state.ai), sign('Docker', state.docker))
  if ($('reports').dataset.names !== String(state.reports)) {
    $('reports').dataset.names = String(state.reports)
    $('reports').replaceChildren(...state.reports.map((name) => make('option', { value: name }, name)))
  }
  $('start').querySelector('button').disabled = state.busy || !state.reports.length
  $('fetch').disabled = state.busy || !state.docker
  const code = state.code
  if (code.problem) return $('code').replaceChildren(`Code: ${code.problem}`)
  const parts = [make('p', {}, `Code: ${code.commit}`)]
  if (code.fixed) {
    parts.push(make('p', {}, 'The agents already fixed this code.'))
    parts.push(make('button', { type: 'button', disabled: state.busy, onclick: () => press(() => call('/api/go-back', {})) }, 'Go back to before the fix'))
  }
  const text = JSON.stringify([code, state.busy])
  if ($('code').dataset.drawn === text) return
  $('code').dataset.drawn = text
  $('code').replaceChildren(...parts)
}

function drawRuns(runs) {
  const text = JSON.stringify([runs, open])
  if ($('runs').dataset.drawn === text) return
  $('runs').dataset.drawn = text
  const focused = document.activeElement?.dataset?.run
  $('runs').replaceChildren(
    ...runs.map((run) => {
      const button = make(
        'button',
        { type: 'button', onclick: () => { open = run.id; say(''); refresh() } },
        make('strong', {}, describe(run)),
        make('small', {}, `${run.reports}, ${time(run.started)}`),
      )
      button.dataset.run = run.id
      button.setAttribute('aria-current', String(run.id === open))
      return make('li', {}, button)
    }),
  )
  if (!runs.length) $('runs').append(make('li', {}, 'None yet'))
  if (focused) $('runs').querySelector(`[data-run="${focused}"]`)?.focus()
}

const quote = (text, by) => make('blockquote', {}, text, make('small', {}, by))

function triage({ summary }) {
  return [
    make('p', {}, summary.findings ? `${summary.findings} findings, grouped into ${summary.problems} problems. The most urgent:` : 'The scanners found no problems.'),
    make('ul', {}, ...summary.first.map((line) => make('li', {}, line))),
    summary.missing.length ? make('p', {}, `No ${summary.missing.join(' or ')} data, so the order may be wrong.`) : null,
  ]
}

function investigator({ case: found, explanation }) {
  return [
    make('p', {}, found.file ? `${found.holes} findings come from ${found.file}, line ${found.line}:` : `${found.holes} findings. Their place in the code was not found.`),
    found.file ? make('pre', {}, found.text || '(hidden, because it is a secret)') : null,
    quote(explanation.text, explanation.by),
  ]
}

function remediation(run) {
  const { advice, options, case: found, decision } = run.state
  const option = options.find((one) => one.name === advice.option)
  const parts = [
    make('p', {}, `${option.title}. Change in ${found.file}, line ${found.line}:`),
    make('pre', {}, make('span', { className: 'old' }, `- ${option.old}`), ...option.new.map((line) => make('span', { className: 'new' }, `+ ${line}`))),
    quote(advice.reason, `${advice.by}. It chose from ${options.length} safe fixes.`),
  ]
  if (decision) parts.push(make('p', {}, `${decision.approved ? 'Approved' : 'Rejected'} by ${decision.person}`))
  if (run.status === 'waiting' && !state.saved_only) {
    const send = (approved) => () => press(() => call(`/api/runs/${run.id}/answer`, { approved }))
    parts.push(make('p', {}, state.docker ? 'Nothing is changed until you approve.' : 'Open Docker Desktop before you approve. It is needed to check the fix.'))
    parts.push(
      make(
        'div',
        { className: 'answer' },
        make('button', { type: 'button', className: 'main', disabled: !state.docker || state.busy, onclick: send(true) }, 'Approve this fix'),
        make('button', { type: 'button', className: 'no', disabled: state.busy, onclick: send(false) }, 'Reject'),
      ),
    )
  }
  return parts
}

const counted = ({ scanner = 'trivy' }) =>
  scanner === 'trivy' ? 'This counts high and critical holes that have a fix.' : `Checked again with ${plain(scanner)}, in the changed file.`

function sending(run) {
  if (run.share) {
    return [
      make('p', {}, `Sent to GitHub, to go into ${run.share.into}. A person still has to merge it.`),
      make('p', {}, make('a', { href: run.share.url, target: '_blank', rel: 'noopener' }, 'Open the pull request page')),
    ]
  }
  if (run.state.outcome !== 'FIXED' || state.saved_only) return []
  const send = () => press(() => call(`/api/runs/${run.id}/share`, {}))
  return [make('div', { className: 'answer' }, make('button', { type: 'button', disabled: state.busy, onclick: send }, 'Send this fix to GitHub'))]
}

function validation(run) {
  const { check, branch } = run.state
  return [
    make('div', { className: check.verdict === 'FIXED' ? 'result good' : 'result' }, make('strong', {}, plain(check.verdict)), `${check.before} findings before, ${check.left + check.new} now`),
    make('p', {}, `${check.gone} gone, ${check.left} left, ${check.new} new. ${counted(check)}`),
    check.open.length ? make('ul', {}, ...check.open.slice(0, 10).map((line) => make('li', {}, line))) : null,
    make('p', {}, `The change is on the branch ${branch}, not on main.`),
    ...sending(run),
  ]
}

function drawRun(run) {
  const text = JSON.stringify([run, state.docker, state.busy])
  if (text === last) return
  last = text
  const known = run.state
  const stages = [
    ['Triage', 'What should be fixed first?', ['triage'], known.summary && triage(known)],
    ['Investigator', 'Where does it come from?', ['investigate'], known.case && investigator(known)],
    ['Remediation', 'How can it be fixed?', ['remediate', 'approve'], known.advice && remediation(run)],
    ['Validation', 'Did it really work?', ['apply', 'validate'], known.check && validation(run)],
  ]
  $('run').replaceChildren(
    make('div', { className: 'title' }, make('h2', {}, describe(run)), make('p', {}, `${run.reports}. Saved result from ${time(run.updated)}`)),
    make(
      'div',
      {},
      ...stages.map(([name, question, agents, parts]) => {
        const working = run.status === 'running' && agents.includes(run.agent)
        const now = working || (run.status === 'waiting' && name === 'Remediation')
        return make(
          'section',
          { className: `stage ${now ? 'now' : parts ? '' : 'later'}` },
          make('h3', {}, name),
          make('p', {}, question),
          ...(parts || []),
          working ? make('p', {}, name === 'Validation' ? 'Making the change and scanning it again. This can take some minutes...' : 'Working. The AI can take a minute or two...') : null,
        )
      }),
    ),
  )
  if (run.status === 'running') $('run').querySelector('.title p').textContent = `${run.reports}. Working now`
  const note = run.problem || (known.outcome && !known.check && known.note)
  if (note) $('run').querySelector('.title').after(make('p', { className: 'stage note' }, note.charAt(0).toUpperCase() + note.slice(1)))
}

async function refresh() {
  try {
    state = await call('/api/status')
    const runs = await call('/api/runs')
    if (!open && runs.length) open = runs[0].id
    drawStatus()
    drawRuns(runs)
    if (open) drawRun(await call(`/api/runs/${open}`))
    else $('run').replaceChildren(make('p', {}, 'Choose the scanner reports and run the agents. Nothing is changed before you approve it.'))
  } catch {
    $('status').replaceChildren(make('span', { className: 'off' }, 'This page has lost its program. Start it again.'))
  }
}

$('start').addEventListener('submit', (event) => {
  event.preventDefault()
  press(async () => { open = (await call('/api/runs', { reports: $('reports').value })).id })
})

$('fetch').addEventListener('click', () =>
  press(async () => {
    const { build } = await call('/api/fetch', {})
    await refresh()
    $('reports').value = 'latest'
    say(`The reports of Jenkins build ${build} are ready as "latest".`, true)
  }),
)

async function loop() {
  await refresh()
  setTimeout(loop, state.busy ? 1500 : 4000)
}
loop()
