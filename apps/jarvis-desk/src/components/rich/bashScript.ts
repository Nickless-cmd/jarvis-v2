// Bevar én handling pr. registreret kald. Vis kun kendte flag i titlen,
// så et argument, et filnavn eller scriptets indhold ikke følger med.
export function scriptStart(cmd: string): string | undefined {
  const action = cmd.trim().replace(/^cd\s+[\w./-]+\s*&&\s*/, '')
  const start = /^(?:[\w.-]*\/)*(python(?:3(?:\.\d+)?)?|bash|sh|node)[ \t]+/.exec(action)
  if (!start?.[1]) return undefined

  const name = start[1]
  const shell = name === 'bash' || name === 'sh'
  const flag = shell ? /^-[eufilx]+$/ : name === 'node' ? /^--input-type=(module|commonjs)$/ : /^-[BEIOPqSsu]+$/
  const inline = shell ? /^-[eufilx]*c$/ : name === 'node' ? /^(-e|--eval)$/ : /^-c$/
  let rest = action.slice(start[0].length)
  let title = name
  while (rest) {
    const heredoc = /^(-[ \t]*)?<<[^<]/.exec(rest)
    if (heredoc) return title + (heredoc[1] ? ' -' : '') + ' <<…'
    const option = /^(-\S+)[ \t]+(?=\S)/.exec(rest)
    if (!option?.[1]) break
    title += ' ' + option[1]
    if (inline.test(option[1])) return title + ' …'
    if (!flag.test(option[1])) break
    rest = rest.slice(option[0].length)
  }
  return undefined
}
