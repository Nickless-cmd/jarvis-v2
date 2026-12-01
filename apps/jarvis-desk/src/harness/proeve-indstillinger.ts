/** Sætter prøvens valg FØR resten af siden indlæses (importeres først i visuel-proeve.tsx): working-step-crossfaden (`?crossfade=organisk|original`). */
const q = new URLSearchParams(location.search)
try { localStorage.setItem('jarvis-desk:titel-crossfade', q.get('crossfade') === 'organisk' ? 'organisk' : 'original') } catch { /* uden localStorage gælder originalen */ }
