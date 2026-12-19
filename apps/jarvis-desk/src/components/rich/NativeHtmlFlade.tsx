/**
 * HTML is temporarily unavailable: an opaque sandbox with this document's CSP
 * still permits frame navigation, so arbitrary script can transmit its contents.
 * Restore the interactive renderer only after the network boundary is enforced.
 */
export function HtmlFlade({ spec }: { spec: { title: string; html: string } }) {
  return <section className="native-rich native-html" aria-label={spec.title || 'Flade'}>
    {spec.title ? <h4 className="native-rich-title">{spec.title}</h4> : null}
    <p role="status">HTML-fladen er midlertidigt utilgængelig.</p>
  </section>
}
