const mockGetItem = jest.fn()
const mockSetItem = jest.fn()
jest.mock('expo-secure-store', () => ({ getItemAsync: (...args: unknown[]) => mockGetItem(...args), setItemAsync: (...args: unknown[]) => mockSetItem(...args) }))
import { markRoutineCapability, routineCapabilityObserved } from './routineCapability'

beforeEach(() => { mockGetItem.mockReset(); mockSetItem.mockReset() })

it('persists scoped capability per server and reads it after a process restart', async () => {
  mockGetItem.mockResolvedValue(null)
  await markRoutineCapability('https://one.test/')
  expect(mockSetItem).toHaveBeenCalledTimes(1)
  const stored = mockSetItem.mock.calls[0][1]
  mockGetItem.mockResolvedValue(stored)
  expect(await routineCapabilityObserved('https://one.test/')).toBe(true)
  expect(await routineCapabilityObserved('https://two.test/')).toBe(false)
})

it('fails closed on unreadable or malformed capability state', async () => {
  mockGetItem.mockRejectedValueOnce(new Error('locked'))
  await expect(routineCapabilityObserved('https://one.test')).rejects.toThrow()
  mockGetItem.mockResolvedValueOnce('not-json')
  await expect(routineCapabilityObserved('https://one.test')).rejects.toThrow()
  mockGetItem.mockResolvedValueOnce(null)
  mockSetItem.mockRejectedValueOnce(new Error('locked'))
  await expect(markRoutineCapability('https://one.test')).rejects.toThrow()
})
