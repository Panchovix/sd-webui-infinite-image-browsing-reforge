// The extension runs in a same-origin srcdoc iframe. Resolve controls per
// action because Gradio can unmount and recreate tabs while IIB is open.
export const mediaTargets = [
  { tab: 'txt2img', label: 'sendToTxt2media' },
  { tab: 'video', label: 'sendToVideo' },
  { tab: 'audio', label: 'sendToAudio' }
] as const

export type MediaTab = typeof mediaTargets[number]['tab']

export function availableTargets (host = window.frameElement?.ownerDocument) {
  if (!host?.getElementById('iib_hidden_media_info')) return null
  return mediaTargets.filter(({ tab }) => host.getElementById('iib_hidden_params_' + tab))
}

export async function sendParameters (tab: MediaTab, info: string, host = window.frameElement?.ownerDocument) {
  const input = host?.querySelector<HTMLTextAreaElement>('#iib_hidden_media_info textarea')
  const button = host?.getElementById('iib_hidden_params_' + tab)
  // An empty field makes WebUI paste the last generation from params.txt.
  if (!input || !button || !info.trim()) return false
  info = info.replace(/\r\n?/g, '\n')
  input.value = info
  input.dispatchEvent(new Event('input', { bubbles: true }))
  await new Promise<void>(resolve => requestAnimationFrame(() => resolve()))
  if (!button.isConnected || !input.isConnected || input.value !== info) return false
  button.click()
  return true
}
