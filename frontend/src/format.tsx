const reasons: Record<string, string> = {
  timeout: 'No response in time',
  dns_error: 'Host name not found',
  connection_failed: 'Could not connect',
  tls_error: 'Certificate or TLS problem',
  invalid_response: 'Not a valid HTTP response',
  blocked_target: 'Private address, not allowed',
}

export const describe = (check: { http_status: number | null; error_code: string | null }) =>
  check.http_status !== null ? `HTTP ${check.http_status}` : reasons[check.error_code ?? '']

export const localTime = (iso: string) => (
  <time dateTime={iso}>{new Date(iso).toLocaleString()}</time>
)

export function duration(start: string, end: string) {
  const seconds = Math.round((Date.parse(end) - Date.parse(start)) / 1000)
  if (seconds < 60) return `${seconds} s`
  const minutes = Math.floor(seconds / 60)
  if (minutes < 60) return `${minutes} min ${seconds % 60} s`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} h ${minutes % 60} min`
  return `${Math.floor(hours / 24)} d ${hours % 24} h`
}
