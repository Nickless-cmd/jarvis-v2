import { beforeEach, describe, expect, it, vi } from 'vitest'

const apiFetch = vi.fn()
vi.mock('./api', () => ({
  apiFetch: (...args: unknown[]) => apiFetch(...args),
}))

import {
  getMcAgents,
  getMcCostsDaily,
  getMcEvents,
  getMcRunDetail,
  getMcRuns,
  getMcScheduledTasks,
} from './missionControlApi'

const cfg = { apiBaseUrl: 'http://mc.test', authToken: 'tok' }

describe('missionControlApi', () => {
  beforeEach(() => {
    apiFetch.mockReset()
  })

  it('getMcRuns medtager igangværende kørsel og afleder active_run', async () => {
    apiFetch.mockResolvedValue({
      runs: [
        { run_id: 'visible-live', status: 'running', model: 'deepseek' },
        { run_id: 'visible-done', status: 'completed', model: 'deepseek' },
      ],
      count: 2,
      failed_count: 0,
    })
    const res = await getMcRuns(cfg, 20)
    expect(res.recent_runs).toHaveLength(2)
    expect(res.active_run).toEqual({ run_id: 'visible-live', status: 'running' })
    expect(res.summary?.active).toBe(true)
  })

  it('getMcAgents læser agents-feltet (ikke model-pool rosteret) og beregner summary', async () => {
    apiFetch.mockResolvedValue({
      roster: [{ model_key: 'mistral/ministral-3b-latest', status: 'inactive' }],
      agents: [
        { agent_id: 'a-1', role: 'executor', status: 'active', tokens_burned: 1500 },
        { agent_id: 'a-2', role: 'researcher', status: 'completed', tokens_burned: 500 },
      ],
      count: 2,
    })
    const res = await getMcAgents(cfg)
    expect(res.agents).toHaveLength(2)
    expect(res.agents[0]?.agent_id).toBe('a-1')
    expect(res.summary).toEqual({
      agent_count: 2,
      active_count: 1,
      completed_count: 1,
      failed_count: 0,
      token_burn_total: 2000,
    })
  })

  it('kaster fejl når serveren svarer 200 med degraded=true (fejl må ikke ligne nul)', async () => {
    apiFetch.mockResolvedValue({ runs: [], count: 0, failed_count: 0, degraded: true, error_type: 'OperationalError' })
    await expect(getMcRuns(cfg)).rejects.toThrow(/kørslerne kunne ikke læses/)

    apiFetch.mockResolvedValue({ run: null, found: false, degraded: true, error_type: 'OperationalError' })
    await expect(getMcRunDetail(cfg, 'r-1')).rejects.toThrow(/kørselsdetalje kunne ikke læses/)

    apiFetch.mockResolvedValue({ agents: [], count: 0, roster: [], degraded: true, error_type: 'OperationalError' })
    await expect(getMcAgents(cfg)).rejects.toThrow(/agenterne kunne ikke læses/)

    apiFetch.mockResolvedValue({ tasks: [], count: 0, degraded: true, error_type: 'OperationalError' })
    await expect(getMcScheduledTasks(cfg)).rejects.toThrow(/planlagte opgaver kunne ikke læses/)

    apiFetch.mockResolvedValue({ items: [], count: 0, degraded: true, error_type: 'OperationalError' })
    await expect(getMcEvents(cfg)).rejects.toThrow(/hændelser kunne ikke læses/)

    apiFetch.mockResolvedValue({ days: [], today_cost: 0, degraded: true, error_type: 'OperationalError' })
    await expect(getMcCostsDaily({ apiBaseUrl: 'http://mc-degraded.test', authToken: 'tok' })).rejects.toThrow(/forbrugsdata kunne ikke læses/)
  })
})
