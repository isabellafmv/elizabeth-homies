// Unit tests for the camera capture helpers (src/lib/capture.ts): `npm test`.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { cameraErrorKey, photoFileName, placePhoto, promptKey, videoConstraints } from '../src/lib/capture.ts'

const named = (name: string) => Object.assign(new Error(name), { name })

test('error names map to i18n ids', () => {
  assert.equal(cameraErrorKey(named('NotAllowedError'), true, true), 'camera_denied')
  assert.equal(cameraErrorKey(named('NotFoundError'), true, true), 'camera_none')
  assert.equal(cameraErrorKey(named('NotReadableError'), true, true), 'camera_busy')
  assert.equal(cameraErrorKey(named('Weird'), true, true), 'camera_failed')
  assert.equal(cameraErrorKey({ name: 'NotAllowedError' }, true, true), 'camera_denied')
})

test('insecure context or no mediaDevices wins over the error', () => {
  assert.equal(cameraErrorKey(named('NotAllowedError'), false, true), 'camera_insecure')
  assert.equal(cameraErrorKey(null, true, false), 'camera_insecure')
})

test('file names keep upload order', () => {
  assert.equal(photoFileName(0), 'booklet-01.jpg')
  assert.equal(photoFileName(11), 'booklet-12.jpg')
})

test('a retake replaces its slot, otherwise append', () => {
  assert.deepEqual(placePhoto(['a', 'b'], 'c', null), ['a', 'b', 'c'])
  assert.deepEqual(placePhoto(['a', 'b'], 'c', 0), ['c', 'b'])
  assert.deepEqual(placePhoto(['a', 'b'], 'c', 5), ['a', 'b', 'c'])
})

test('first slot asks for the personal-data spread', () => {
  assert.equal(promptKey(0, null), 'camera_first_spread')
  assert.equal(promptKey(2, null), 'camera_other_spreads')
  assert.equal(promptKey(2, 0), 'camera_first_spread')
})

test('a chosen camera wins over facingMode', () => {
  assert.deepEqual((videoConstraints('cam1').video as MediaTrackConstraints).deviceId, { exact: 'cam1' })
  assert.equal((videoConstraints(null).video as MediaTrackConstraints).facingMode, 'environment')
})
