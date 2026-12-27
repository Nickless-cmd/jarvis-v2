import type { InspectorTarget } from './inspectorTargets'

export const MIN_WIDTH = 320
export const MAX_WIDTH_FRACTION = 0.7 // af vinduesbredden — clamps i SplitLayout, ikke her

export interface PanelState {
  open: boolean
  width: number
  target: InspectorTarget | null
  previousTarget: InspectorTarget | null
  older: readonly InspectorTarget[]
  page: number
}

export type PanelAction =
  | { type: 'open-target'; target: InspectorTarget; rememberCurrent?: boolean }
  | { type: 'back' }
  | { type: 'close' }
  | { type: 'toggle' }
  | { type: 'resize'; width: number }

export function initialPanelState(width: number): PanelState {
  return { open: false, width: Math.max(MIN_WIDTH, width), target: null, previousTarget: null, older: [], page: 0 }
}

export function panelReducer(state: PanelState, action: PanelAction): PanelState {
  switch (action.type) {
    case 'open-target':
      return {
        ...state,
        open: true,
        target: action.target,
        page: state.page + 1,
        // Retain at most eight snapshots, even when following circular links.
        older: action.rememberCurrent && state.previousTarget
          ? [...state.older, state.previousTarget].slice(-7) : [],
        previousTarget: action.rememberCurrent ? state.target : null,
      }
    case 'back':
      if (state.previousTarget) return {
        ...state, open: true, target: state.previousTarget, page: state.page - 1,
        previousTarget: state.older.at(-1) ?? null, older: state.older.slice(0, -1),
      }
      return initialPanelState(state.width)
    case 'close':
      return initialPanelState(state.width)
    case 'toggle':
      return { ...state, open: !state.open }
    case 'resize':
      return { ...state, width: Math.max(MIN_WIDTH, action.width) }
    default:
      return state
  }
}
