import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import { BlocksRenderer } from '../rich/BlocksRenderer'
import { streamReducer, initialStreamState } from '../../lib/streamReducer'
import type { ContentBlock, StreamEvent } from '../../lib/sseProtocol'

const blocks: ContentBlock[] = [
  { type: 'tool_use', id: 't1', name: 'read_file', input: { path: '/a.py' }, status: 'done', result: 'x' },
  { type: 'tool_use', id: 't2', name: 'read_file', input: { path: '/b.py' }, status: 'done', result: 'y' },
  { type: 'tool_use_summary', summary: 'Læste værnet', preceding_tool_use_ids: ['t1', 't2'], thinking_summary: 'Ville finde værnet i ruten' },
  { type: 'text', text: 'Fundet.' },
]

describe('fælles visning af arbejdsdetaljer', () => {
  it('grupperer værktøjer og bevarer rundens syntese', () => {
    const { container } = render(<BlocksRenderer blocks={blocks} density="compact" streaming={false} visTankeResumeer />)
    expect(container.querySelectorAll('.toolgroup:not(.tanke-linje)')).toHaveLength(1)
    expect(screen.getByTestId('tanke-resume')).toHaveTextContent('Ville finde værnet i ruten')
    expect(screen.getByText('Fundet.')).toBeInTheDocument()
  })
  it('bevarer live-resuméet fra streamen', () => {
    const s = streamReducer(initialStreamState(), { type: 'system_event', kind: 'tool_round_label', payload: { etiket: '', tool_use_ids: ['t1'], tanke_resume: 'Ville læse testen' } } as unknown as StreamEvent)
    expect(s.tankeResumeer).toEqual({ t1: 'Ville læse testen' })
  })
})
