import * as audio from 'expo-audio'
import { microphonePermission } from './microphonePermission'

beforeEach(() => jest.clearAllMocks())

it.each([true, false])('undgår ny Android-aktivitet ved afgjort tilladelse %s', async granted => {
  ;(audio.getRecordingPermissionsAsync as jest.Mock).mockResolvedValueOnce({granted, canAskAgain: false})
  expect((await microphonePermission()).granted).toBe(granted)
  expect(audio.requestRecordingPermissionsAsync).not.toHaveBeenCalled()
})

it('spørger når tilladelsen stadig mangler', async () => {
  expect((await microphonePermission()).granted).toBe(true)
  expect(audio.requestRecordingPermissionsAsync).toHaveBeenCalledTimes(1)
})
