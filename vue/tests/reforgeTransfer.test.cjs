const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { join } = require('node:path')
const { test } = require('node:test')
const { runInNewContext } = require('node:vm')
const ts = require('typescript')

const code = ts.transpileModule(readFileSync(join(__dirname, '../src/util/reforgeTransfer.ts'), 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 }
}).outputText

function fixture () {
  const calls = []
  const input = {
    isConnected: true, value: 'old',
    dispatchEvent (event) { calls.push([event.type, event.bubbles, this.value]) }
  }
  const buttons = new Map(['txt2img', 'audio', 'video'].map(tab => [
    'iib_hidden_params_' + tab, { isConnected: true, click: () => calls.push(tab) }
  ]))
  const host = {
    getElementById: id => id === 'iib_hidden_media_info' ? input : buttons.get(id),
    querySelector: sel => sel === '#iib_hidden_media_info textarea' ? input : null
  }
  const exports = {}
  runInNewContext(code, {
    exports, Event, window: { frameElement: { ownerDocument: host } },
    requestAnimationFrame: cb => setImmediate(cb)
  })
  return { ...exports, calls, buttons, input }
}

test('only mounted reForge targets appear and txt2media uses the txt2img binding', async () => {
  const { availableTargets, sendParameters, buttons, calls } = fixture()
  assert.equal(availableTargets({ getElementById: () => null }), null)
  buttons.delete('iib_hidden_params_video')
  assert.deepEqual(Array.from(availableTargets(), t => t.tab), ['txt2img', 'audio'])
  assert.equal(await sendParameters('video', 'example'), false)
  assert.equal(await sendParameters('txt2img', 'hello'), true)
  assert.deepEqual(calls, [['input', true, 'hello'], 'txt2img'])
})

test('metadata is passed as text to each media tab after the input event', async () => {
  const { sendParameters, calls } = fixture()
  const text = 'Luz del sur\nNegative prompt: blur\nSteps: 20, Seed: 0, FPS: 24'
  for (const tab of ['audio', 'video']) {
    assert.equal(await sendParameters(tab, text), true)
    assert.deepEqual(calls.splice(0), [['input', true, text], tab])
  }
})

test('empty, superseded and unmounted transfers never trigger stale pastes', async () => {
  const { sendParameters, calls, input, buttons } = fixture()
  assert.equal(await sendParameters('audio', '   '), false)
  assert.equal(calls.length, 0)
  const first = sendParameters('video', 'before')
  input.value = 'after'
  assert.equal(await first, false)
  const second = sendParameters('audio', 'next')
  buttons.get('iib_hidden_params_audio').isConnected = false
  assert.equal(await second, false)
  assert.ok(calls.every(x => x[0] === 'input'))
})
