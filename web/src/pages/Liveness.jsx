import { useEffect, useRef, useState } from 'react'
import {
  Camera,
  CameraOff,
  ImageUp,
  MonitorSmartphone,
  Printer,
  ShieldAlert,
  ShieldCheck,
  Upload,
  UserCheck,
} from 'lucide-react'
import { api } from '../api'
import { useToast } from '../components/Toast'
import { SectionNote, Spinner } from '../components/ui'

function PhotoVerdict({ result }) {
  if (!result) return null
  const live = result.verdict === 'live'
  const title = live
    ? 'Real person — live face'
    : result.suspected_source === 'phone screen'
      ? 'Phone screen suspected — spoof'
      : result.suspected_source === 'printed photo'
        ? 'Printed photo suspected — spoof'
        : 'Spoof suspected — printed photo or screen'
  const Icon = live ? UserCheck : result.suspected_source === 'phone screen' ? MonitorSmartphone : Printer
  return (
    <div
      className={`mt-4 rounded-xl border px-5 py-4 ${
        live ? 'border-emerald-200 bg-emerald-50' : 'border-red-200 bg-red-50'
      }`}
    >
      <div className="flex flex-wrap items-center gap-2">
        <Icon className={`h-6 w-6 ${live ? 'text-emerald-600' : 'text-red-600'}`} />
        <p className={`text-[15px] font-semibold ${live ? 'text-emerald-800' : 'text-red-800'}`}>
          {title}
        </p>
        <span className="ml-auto font-mono text-xs text-slate-600">
          real-face score {Number(result.score).toFixed(3)}
        </span>
      </div>
      <p className="mt-1.5 text-[12px] leading-relaxed text-slate-600">{result.detail}</p>
      {result.face_results?.length > 1 ? (
        <ul className="mt-3 space-y-1.5">
          {result.face_results.map((face, index) => (
            <li
              key={index}
              className="flex items-center gap-2 rounded-lg bg-white/70 px-3 py-1.5 text-[11px] text-slate-700 ring-1 ring-slate-200"
            >
              {face.verdict === 'live' ? (
                <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-emerald-600" />
              ) : (
                <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-red-600" />
              )}
              <span className="font-medium">Face {index + 1}</span>
              <span>{face.verdict === 'live' ? 'real' : `spoof${face.suspected_source ? ` · ${face.suspected_source}` : ''}`}</span>
              <span className="ml-auto font-mono text-slate-500">
                score {Number(face.score).toFixed(3)}
              </span>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  )
}

function BlinkVerdict({ result }) {
  if (!result) return null
  const live = result.verdict === 'live'
  return (
    <div
      className={`mt-4 rounded-lg border px-4 py-3 ${
        live ? 'border-emerald-200 bg-emerald-50' : 'border-red-200 bg-red-50'
      }`}
    >
      <div className="flex items-center gap-2">
        {live ? (
          <ShieldCheck className="h-4 w-4 text-emerald-600" />
        ) : (
          <ShieldAlert className="h-4 w-4 text-red-600" />
        )}
        <p className={`text-[13px] font-semibold ${live ? 'text-emerald-800' : 'text-red-800'}`}>
          {live ? 'Live — blink detected' : 'Spoof suspected — no blink motion'}
        </p>
        <span className="ml-auto font-mono text-xs text-slate-600">
          ratio {Number(result.score).toFixed(2)} · need {Number(result.threshold).toFixed(1)}
        </span>
      </div>
      <p className="mt-1 text-[11px] leading-relaxed text-slate-600">{result.detail}</p>
    </div>
  )
}

export default function Liveness() {
  const { push } = useToast()
  const videoRef = useRef(null)
  const streamRef = useRef(null)
  const [camera, setCamera] = useState(false)
  const [busy, setBusy] = useState('')
  const [photoFile, setPhotoFile] = useState(null)
  const [photoPreview, setPhotoPreview] = useState('')
  const [photoResult, setPhotoResult] = useState(null)
  const [blinkFiles, setBlinkFiles] = useState([])
  const [blinkResult, setBlinkResult] = useState(null)
  const [blinkPreview, setBlinkPreview] = useState('')
  const [available, setAvailable] = useState(true)

  useEffect(() => {
    return () => {
      streamRef.current?.getTracks().forEach((track) => track.stop())
    }
  }, [])

  useEffect(() => {
    if (!photoFile) {
      setPhotoPreview('')
      return undefined
    }
    const url = URL.createObjectURL(photoFile)
    setPhotoPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [photoFile])

  useEffect(() => {
    if (!blinkFiles.length) {
      setBlinkPreview('')
      return undefined
    }
    const url = URL.createObjectURL(blinkFiles[0])
    setBlinkPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [blinkFiles])

  function handleError(err) {
    if (/not installed|501/i.test(err.message)) {
      setAvailable(false)
      push('Liveness module is not installed on the backend', 'error')
    } else {
      push(err.message, 'error')
    }
  }

  async function runPhotoCheck() {
    if (!photoFile) {
      push('Upload a photo first', 'error')
      return
    }
    setBusy('photo')
    setPhotoResult(null)
    const form = new FormData()
    form.append('strategy', 'lbp')
    form.append('files', photoFile)
    try {
      setPhotoResult(await api.liveness(form))
    } catch (err) {
      handleError(err)
    } finally {
      setBusy('')
    }
  }

  async function startCamera() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 480 } },
        audio: false,
      })
      streamRef.current = stream
      if (videoRef.current) videoRef.current.srcObject = stream
      setCamera(true)
    } catch (err) {
      push(`Camera unavailable: ${err.message}`, 'error')
    }
  }

  function stopCamera() {
    streamRef.current?.getTracks().forEach((track) => track.stop())
    streamRef.current = null
    setCamera(false)
  }

  function grabFrame() {
    const video = videoRef.current
    const canvas = document.createElement('canvas')
    canvas.width = video.videoWidth || 640
    canvas.height = video.videoHeight || 480
    canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height)
    return new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.9))
  }

  async function runBlinkCamera() {
    if (!camera) {
      push('Start the camera first', 'error')
      return
    }
    setBusy('blink')
    setBlinkResult(null)
    try {
      const frames = []
      for (let index = 0; index < 8; index += 1) {
        const blob = await grabFrame()
        frames.push(new File([blob], `frame_${index}.jpg`, { type: 'image/jpeg' }))
        await new Promise((resolve) => window.setTimeout(resolve, 180))
      }
      setBlinkFiles(frames)
      const form = new FormData()
      form.append('strategy', 'blink')
      frames.forEach((frame) => form.append('files', frame))
      setBlinkResult(await api.liveness(form))
    } catch (err) {
      handleError(err)
    } finally {
      setBusy('')
    }
  }

  async function runBlinkFiles() {
    if (blinkFiles.length < 4) {
      push('Select at least 4 frames', 'error')
      return
    }
    setBusy('blink')
    setBlinkResult(null)
    const form = new FormData()
    form.append('strategy', 'blink')
    blinkFiles.forEach((file) => form.append('files', file))
    try {
      setBlinkResult(await api.liveness(form))
    } catch (err) {
      handleError(err)
    } finally {
      setBusy('')
    }
  }

  return (
    <div className="space-y-6">
      {!available ? (
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-[12px] text-amber-800">
          The backend returned 501: <code className="font-mono">scripts/liveness.py</code> is missing.
          Restart uvicorn after adding it.
        </div>
      ) : null}

      <section className="card">
        <div className="card-head">
          <div>
            <h2 className="card-title">Check a photo: real face, printed photo, or phone screen?</h2>
            <p className="card-sub">
              Upload one photo with a face. The checker scores texture, sharpness and screen moire
              for every face in it.
            </p>
          </div>
          <ShieldCheck className="h-5 w-5 text-slate-400" />
        </div>
        <div className="grid grid-cols-2 items-start gap-6 px-5 py-4">
          <div>
            <label className="flex cursor-pointer flex-col items-center gap-1.5 rounded-lg border-2 border-dashed border-line bg-canvas/50 px-4 py-8 text-center hover:bg-canvas">
              <ImageUp className="h-5 w-5 text-brand-500" />
              <span className="text-[13px] font-medium">Drop a photo here or click to browse</span>
              <span className="text-[11px] text-muted">
                A real face, a photo of a print, or a photo of a phone screen — one file is enough
              </span>
              <input
                type="file"
                accept="image/*"
                className="hidden"
                onChange={(event) => {
                  setPhotoFile(event.target.files?.[0] || null)
                  setPhotoResult(null)
                }}
              />
            </label>
            {photoFile ? (
              <p className="mt-2 truncate text-[11px] text-muted">{photoFile.name}</p>
            ) : null}
            <button
              onClick={runPhotoCheck}
              disabled={busy === 'photo' || !photoFile}
              className="btn-primary mt-4 w-full"
            >
              {busy === 'photo' ? <Spinner label="Checking photo…" /> : 'Check photo'}
            </button>
            <div className="mt-4 grid grid-cols-3 gap-2 text-center">
              {[
                [UserCheck, 'Real person', 'live'],
                [Printer, 'Printed photo', 'spoof'],
                [MonitorSmartphone, 'Phone screen', 'spoof'],
              ].map(([Icon, label, verdict]) => (
                <div key={label} className="rounded-lg border border-line bg-canvas/50 px-2 py-2.5">
                  <Icon className="mx-auto h-4 w-4 text-slate-500" />
                  <p className="mt-1 text-[11px] font-medium text-ink">{label}</p>
                  <p className="text-[10px] text-muted">{verdict}</p>
                </div>
              ))}
            </div>
          </div>
          <div>
            {photoPreview ? (
              <img
                src={photoPreview}
                alt="Uploaded photo to check"
                className="max-h-80 w-full rounded-lg border border-line object-contain bg-canvas/40"
              />
            ) : (
              <div className="flex h-56 flex-col items-center justify-center gap-2 rounded-lg border border-line bg-canvas/40 text-center">
                <ImageUp className="h-6 w-6 text-slate-400" />
                <p className="text-[12px] text-muted">Your photo appears here</p>
              </div>
            )}
            <PhotoVerdict result={photoResult} />
          </div>
        </div>
      </section>

      <section className="card">
        <div className="card-head">
          <div>
            <h2 className="card-title">Optional second check · Blink challenge</h2>
            <p className="card-sub">
              For a live camera only: 8 frames over about 1.5 seconds. Blink once — a still photo
              or paused video cannot blink.
            </p>
          </div>
          <Camera className="h-4 w-4 text-slate-400" />
        </div>
        <div className="grid grid-cols-2 items-start gap-6 px-5 py-4">
          <div>
            <div className="relative overflow-hidden rounded-lg border border-line bg-slate-900">
              <video
                ref={videoRef}
                autoPlay
                muted
                playsInline
                className="aspect-video w-full object-cover"
              />
              {!camera ? (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-1 text-slate-400">
                  <CameraOff className="h-5 w-5" />
                  <span className="text-[11px]">Camera off</span>
                </div>
              ) : null}
            </div>
            <div className="mt-3 flex gap-2">
              {camera ? (
                <button onClick={stopCamera} className="btn-ghost flex-1">
                  <CameraOff className="h-4 w-4" /> Stop camera
                </button>
              ) : (
                <button onClick={startCamera} className="btn-ghost flex-1">
                  <Camera className="h-4 w-4" /> Start camera
                </button>
              )}
              <button
                onClick={runBlinkCamera}
                disabled={!camera || busy === 'blink'}
                className="btn-primary flex-1"
              >
                {busy === 'blink' ? <Spinner label="Capturing…" /> : 'Capture & check'}
              </button>
            </div>
          </div>
          <div>
            <label className="flex cursor-pointer items-center justify-between gap-2 rounded-lg border border-line px-3 py-2 hover:bg-canvas">
              <span className="text-[12px] text-slate-600">
                {blinkFiles.length ? `${blinkFiles.length} frames selected` : 'Select burst frames'}
              </span>
              <Upload className="h-3.5 w-3.5 text-slate-400" />
              <input
                type="file"
                accept="image/*"
                multiple
                className="hidden"
                onChange={(event) => {
                  setBlinkFiles(Array.from(event.target.files || []).slice(0, 10))
                  setBlinkResult(null)
                }}
              />
            </label>
            {blinkPreview ? (
              <img
                src={blinkPreview}
                alt="First blink frame"
                className="mt-2 max-h-32 w-full rounded-lg border border-line object-cover"
              />
            ) : null}
            <button
              onClick={runBlinkFiles}
              disabled={busy === 'blink' || blinkFiles.length < 4}
              className="btn-ghost mt-3 w-full"
            >
              Check uploaded frames
            </button>
            <BlinkVerdict result={blinkResult} />
          </div>
        </div>
      </section>

      <SectionNote>
        The photo checker is calibrated on the real faces and the print/screen/replay samples on
        this machine (<code className="font-mono">python scripts/train_liveness.py</code> to
        retrain). On those training faces it catches most prints and replays; phone screens are the
        hardest and some still pass. Drop real print/screen captures into{' '}
        <code className="font-mono">liveness_data/print|screen</code> and retrain for honest numbers.
        Liveness is a signal, not a guarantee — see BLOCKED.md.
      </SectionNote>
    </div>
  )
}
