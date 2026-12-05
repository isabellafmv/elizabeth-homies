// Booklet photos with the laptop (or tablet) camera: live preview, one photo per double page,
// personal-data spread first (docs/guided-scan.md). Desktop browsers ignore <input capture>,
// so this uses getUserMedia. Photos stay in memory (CLAUDE.md rule 5) and go only to
// /api/read-booklet via the caller; the camera is switched off whenever this closes.
import { useCallback, useEffect, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { cameraAvailable, cameraErrorKey, photoFileName, placePhoto, promptKey, videoConstraints } from '../lib/capture'
import type { T } from '../types'

interface Photo { file: File; url: string }

export function CameraCapture({ T, onDone, onCancel }: { T: T; onDone: (files: File[]) => void; onCancel: () => void }) {
  const videoRef = useRef<HTMLVideoElement>(null)
  const rootRef = useRef<HTMLElement>(null)
  const [photos, setPhotos] = useState<Photo[]>([])
  const [retake, setRetake] = useState<number | null>(null)
  const [startError, setError] = useState<string | null>(null)
  // No camera API here (http, old browser): nothing to start, say so straight away.
  const [unsupported] = useState(() => (cameraAvailable() ? null
    : cameraErrorKey(null, window.isSecureContext, !!navigator.mediaDevices?.getUserMedia)))
  const error = unsupported ?? startError
  const [ready, setReady] = useState(false)
  const [busy, setBusy] = useState(false)
  const [cameras, setCameras] = useState<MediaDeviceInfo[]>([])
  const [deviceId, setDeviceId] = useState<string | null>(null)

  // Start (or switch) the camera; stop every track on switch and on close.
  useEffect(() => {
    if (unsupported) return
    let stream: MediaStream | null = null
    let cancelled = false
    const video = videoRef.current
    navigator.mediaDevices.getUserMedia(videoConstraints(deviceId)).then(async (s) => {
      if (cancelled) { s.getTracks().forEach((t) => t.stop()); return }
      stream = s
      if (video) {
        video.srcObject = s
        await video.play().catch(() => undefined)
      }
      setReady(true)
      // Labels are only filled in once permission is granted.
      const all = await navigator.mediaDevices.enumerateDevices().catch(() => [])
      if (!cancelled) setCameras(all.filter((d) => d.kind === 'videoinput'))
    }).catch((e: unknown) => {
      if (!cancelled) setError(cameraErrorKey(e, true, true))
    })
    return () => {
      cancelled = true
      stream?.getTracks().forEach((t) => t.stop())
      if (video) video.srcObject = null
    }
  }, [deviceId, unsupported])

  const switchCamera = (id: string | null) => {
    setReady(false)
    setError(null)
    setDeviceId(id)
  }

  // Thumbnails are object URLs: free them when the dialog closes.
  const photosRef = useRef(photos)
  useEffect(() => { photosRef.current = photos }, [photos])
  useEffect(() => () => photosRef.current.forEach((p) => URL.revokeObjectURL(p.url)), [])

  useEffect(() => { rootRef.current?.focus() }, [])

  const capture = useCallback(() => {
    const video = videoRef.current
    if (!video || !video.videoWidth || busy) return
    setBusy(true)
    const canvas = document.createElement('canvas')
    canvas.width = video.videoWidth
    canvas.height = video.videoHeight
    canvas.getContext('2d')?.drawImage(video, 0, 0)
    canvas.toBlob((blob) => {
      setBusy(false)
      if (!blob) return
      setPhotos((prev) => {
        const slot = retake !== null && retake < prev.length ? retake : prev.length
        const photo = { file: new File([blob], photoFileName(slot), { type: 'image/jpeg' }), url: URL.createObjectURL(blob) }
        if (slot < prev.length) URL.revokeObjectURL(prev[slot].url)
        return placePhoto(prev, photo, retake)
      })
      setRetake(null)
    }, 'image/jpeg', 0.92)
  }, [busy, retake])

  const remove = (i: number) => {
    setPhotos((prev) => {
      URL.revokeObjectURL(prev[i].url)
      // Names follow the order, so the reader sees the personal-data spread first.
      return prev.filter((_, j) => j !== i).map((p, j) => ({ ...p, file: new File([p.file], photoFileName(j), { type: p.file.type }) }))
    })
    setRetake(null)
  }

  const onKey = (e: KeyboardEvent) => {
    if (e.key === 'Escape') { e.preventDefault(); onCancel() }
  }

  return (
    <section ref={rootRef} className="camera" role="dialog" aria-modal="false" aria-labelledby="camera-title" tabIndex={-1} onKeyDown={onKey}>
      <h3 id="camera-title">{T(promptKey(photos.length, retake))}</h3>
      {error ? (
        <p className="error" role="alert">{T(error)}</p>
      ) : (
        <div className="camera-view">
          <video ref={videoRef} autoPlay playsInline muted aria-label={T('camera_preview')} />
          <div className="camera-frame" aria-hidden="true" />
          {!ready && <p className="camera-wait hint">{T('camera_starting')}</p>}
        </div>
      )}
      {!error && cameras.length > 1 && (
        <label className="camera-switch">{T('camera_switch')}{' '}
          <select value={deviceId ?? ''} onChange={(e) => switchCamera(e.target.value || null)}>
            <option value="">{T('camera_default')}</option>
            {cameras.map((c, i) => <option key={c.deviceId} value={c.deviceId}>{c.label || T('camera_n', { n: i + 1 })}</option>)}
          </select>
        </label>
      )}
      <div className="answers camera-actions">
        {!error && (
          <button type="button" className="big primary" disabled={!ready || busy} onClick={capture}>
            {T(retake !== null ? 'camera_retake_now' : 'camera_capture', { n: (retake ?? photos.length) + 1 })}
          </button>
        )}
        <button type="button" className="big" disabled={!photos.length} onClick={() => onDone(photos.map((p) => p.file))}>
          {T('camera_done', { count: photos.length })}
        </button>
        <button type="button" onClick={onCancel}>{T('camera_cancel')}</button>
      </div>
      <p className="hint" aria-live="polite">{T('camera_count', { count: photos.length })}</p>
      {photos.length > 0 && (
        <ol className="camera-thumbs">
          {photos.map((p, i) => (
            <li key={p.url} className={retake === i ? 'active' : ''}>
              <img src={p.url} alt={T('camera_thumb', { n: i + 1 })} />
              {i === 0 && <span className="tag ok">{T('camera_personal_badge')}</span>}
              <div className="actions">
                <button type="button" onClick={() => setRetake(retake === i ? null : i)} aria-pressed={retake === i}>{T('camera_retake')}</button>
                <button type="button" className="danger" onClick={() => remove(i)}>{T('camera_delete')}</button>
              </div>
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}
