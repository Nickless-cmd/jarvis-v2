// Bevar én handling pr. registreret kald. Koden vises i kommandofolden.
export function scriptStart(cmd: string): string | undefined {
  const action = cmd.trim().replace(/^cd\s+[\w./-]+\s*&&\s*/, '')
  const heredoc = /^(python3?|bash|sh|node)[ \t]+(-[ \t]*)?<<[^<]/.exec(action)
  if (heredoc) return heredoc[1] + (heredoc[2] ? ' -' : '') + ' <<…'
  const inline = /^((?:python3?|bash|sh)[ \t]+-c|node[ \t]+(?:-e|--eval))[ \t]+\S/.exec(action)
  if (inline) return inline[1] + ' …'
  return undefined
}
