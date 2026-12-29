import * as ImagePicker from 'expo-image-picker'
import { Alert } from 'react-native'
import { pickImagesFromGallery } from './imagePicker'

it('vælger flere billeder uden at anmode om adgang til hele galleriet', async () => {
  ;(ImagePicker.launchImageLibraryAsync as jest.Mock).mockResolvedValueOnce({
    canceled: false,
    assets: [
      { uri:'file:///a.jpg', fileName:'a.jpg', mimeType:'image/jpeg' },
      { uri:'file:///b.png', fileName:'b.png', mimeType:'image/png' },
    ],
  })
  expect(await pickImagesFromGallery()).toEqual([
    {uri:'file:///a.jpg', name:'a.jpg', mime:'image/jpeg'},
    {uri:'file:///b.png', name:'b.png', mime:'image/png'},
  ])
  expect(ImagePicker.requestMediaLibraryPermissionsAsync).not.toHaveBeenCalled()
})

it('skelner mellem annullering og fejl i billedvælgeren', async () => {
  const alert = jest.spyOn(Alert, 'alert').mockImplementation(() => undefined)
  try {
    expect(await pickImagesFromGallery()).toEqual([])
    expect(alert).not.toHaveBeenCalled()
    ;(ImagePicker.launchImageLibraryAsync as jest.Mock).mockRejectedValueOnce(new Error('gallery'))
    expect(await pickImagesFromGallery()).toEqual([])
    expect(alert).toHaveBeenCalledTimes(1)
  } finally { alert.mockRestore() }
})
