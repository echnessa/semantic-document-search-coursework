/** Единая точка обращения к REST API. */
export async function api(path, options = {}) {
  let response
  try {
    response = await fetch(`/api${path}`, options)
  } catch {
    throw new Error('Нет связи с сервером. Проверьте, запущено ли приложение.')
  }
  if (response.status === 204) return null
  const payload = await response.json().catch(() => null)
  if (!response.ok) {
    throw new Error(typeof payload?.detail === 'string' ? payload.detail : `Ошибка сервера: ${response.status}`)
  }
  return payload
}

export function post(path, payload) {
  return api(path, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(payload),
  })
}
