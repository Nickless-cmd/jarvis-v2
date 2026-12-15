import { createContext } from 'react'
import type { RenderAckCoordinator } from './renderAck'

/** Private per-turn evidence; offers and nonces are never part of rendered state. */
export const RenderAckContext = createContext<RenderAckCoordinator | null>(null)
