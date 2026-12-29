import { getRecordingPermissionsAsync, requestRecordingPermissionsAsync } from 'expo-audio'

// På Samsung kan selv en allerede godkendt forespørgsel åbne Androids
// tilladelsesaktivitet. AppState går i baggrunden og afbryder optageren.
export async function microphonePermission() {
  const existing = await getRecordingPermissionsAsync()
  if (existing.granted || existing.canAskAgain === false) return existing
  return requestRecordingPermissionsAsync()
}
