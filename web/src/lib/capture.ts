// Camera capture helpers (components/CameraCapture.tsx): pure, so they run under `npm test`.
// Photos live in React state only (CLAUDE.md rule 5): nothing here stores or downloads.

/** True if this browser can show a live camera here (secure context + getUserMedia). */
export const cameraAvailable = (): boolean =>
  typeof window !== 'undefined' && window.isSecureContext && !!navigator.mediaDevices?.getUserMedia

/** Video constraints: the rear camera on a phone or tablet, otherwise the laptop webcam;
 *  a chosen camera (deviceId) wins. High resolution: the reader needs legible handwriting. */
export function videoConstraints(deviceId: string | null): MediaStreamConstraints {
  const size = { width: { ideal: 1920 }, height: { ideal: 1080 } }
  return {
    audio: false,
    video: deviceId ? { deviceId: { exact: deviceId }, ...size } : { facingMode: 'environment', ...size },
  }
}

/** Why the camera could not start, as an i18n template id. */
export function cameraErrorKey(err: unknown, secure: boolean, hasMediaDevices: boolean): string {
  if (!secure || !hasMediaDevices) return 'camera_insecure'
  const name = typeof err === 'object' && err !== null && 'name' in err ? String((err as { name: unknown }).name) : ''
  if (name === 'NotAllowedError' || name === 'SecurityError') return 'camera_denied'
  if (name === 'NotFoundError' || name === 'OverconstrainedError') return 'camera_none'
  if (name === 'NotReadableError' || name === 'AbortError') return 'camera_busy'
  return 'camera_failed'
}

/** File name of the n-th photo (0-based) in upload order; the first is the personal-data spread. */
export function photoFileName(index: number): string {
  return `booklet-${String(index + 1).padStart(2, '0')}.jpg`
}

/** Put a new photo in place: a retake replaces that slot, otherwise it is appended. */
export function placePhoto<P>(photos: P[], photo: P, retake: number | null): P[] {
  if (retake === null || retake < 0 || retake >= photos.length) return [...photos, photo]
  return photos.map((p, i) => (i === retake ? photo : p))
}

/** The prompt above the preview: the first spread has a fixed role (docs/guided-scan.md). */
export function promptKey(count: number, retake: number | null): string {
  const slot = retake ?? count
  return slot === 0 ? 'camera_first_spread' : 'camera_other_spreads'
}
