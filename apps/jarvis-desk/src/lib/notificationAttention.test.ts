import { afterEach, describe, expect, it, vi } from 'vitest'
import { acknowledgeNotifications, markNotificationsRead, NOTIFICATION_READ_EVENT, notificationAttention } from './notificationAttention'

describe('notificationAttention', () => {
  afterEach(() => { localStorage.clear(); vi.restoreAllMocks() })
  it('distinguishes unseen, acknowledged, and read notifications', () => {
    expect(notificationAttention(['a'])).toEqual({ unread: true, attention: true })
    acknowledgeNotifications(['a'])
    expect(notificationAttention(['a'])).toEqual({ unread: true, attention: false })
    markNotificationsRead(['a'])
    expect(notificationAttention(['a'])).toEqual({ unread: false, attention: false })
  })
  it('recovers from corrupt storage and emits changes', () => {
    localStorage.setItem('jarvis-desk:notifikationer:sete-v1', '{')
    expect(notificationAttention(['x']).attention).toBe(true)
    const l = vi.fn(); window.addEventListener(NOTIFICATION_READ_EVENT, l, { once: true }); acknowledgeNotifications(['x'])
    expect(l).toHaveBeenCalledOnce()
  })
  it('caps persisted ids at the newest 500', () => {
    acknowledgeNotifications(Array.from({ length: 510 }, (_, i) => String(i)))
    expect(notificationAttention(['0'])).toEqual({ unread: true, attention: true })
    expect(notificationAttention(['509'])).toEqual({ unread: true, attention: false })
  })
})
