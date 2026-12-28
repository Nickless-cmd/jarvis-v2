export function galleryPending(el: Element) {
  const img = el.querySelector<HTMLImageElement>('img.generated-main')
  return !!el.querySelector('[data-image-loading]') || !!(img && !img.complete)
}
