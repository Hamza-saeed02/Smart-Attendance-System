import { useEffect, useRef, useState } from 'react'
import {
  Camera,
  CameraOff,
  ImageUp,
  ShieldAlert,
  ShieldCheck,
  ScanEye,
  Upload,
} from 'lucide-react'
import { api } from '../api'
import { useToast } from '../components/Toast'
import { SectionNote, Spinner } from '../components/ui'

function Verdict({ result }) {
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
          {live ? 'Live face' : 'Spoof suspected'}
        </p>
        <span className="ml-auto font-mono text-xs text-slate-600">
          score {Number(result.score).toFixed(3)} · threshold {Number(result.threshold).toFixed(2)}
        </span>
      </div>
      <p className="mt-1 text-[11px] leading-relaxed text-slate-600">{result.detail}</p>
      {result.frames ? (
        <div className="mt-2 flex gap-1.5">
          {Array.from({ length: result.frames }).map((_, index) => (
            <span key={index} className="h-1.5 flex-1 rounded-full bg-white/70 ring-1 ring-slate-200" />
          ))}
        </div>
      ) : null}
    </div>
  )
}

export default function Liveness() {
  const { push } = useToast()
  const videoRef = useRef(null)
  const streamRef = useRef(null)
  const [camera, setCamera] = useState(false)
  const [busy, setBusy] = useState('')
  const [passiveFile, setPassiveFile] = useState(null)
  const [passivePreview, setPassivePreview] = useState('')
  const [passiveResult, setPassiveResult] = useState(null)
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
    if (!passiveFile) {
      setPassivePreview('')
      return undefined
    }
    const url = URL.createObjectURL(passiveFile)
    setPassivePreview(url)
    return () => URL.revokeObjectURL(url)
  }, [passiveFile])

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

  async function runPassive() {
    if (!passiveFile) {
      push('Choose a face photo first', 'error')
      return
    }
    setBusy('passive')
    setPassiveResult(null)
    const form = new FormData()
    form.append('strategy', 'lbp')
    form.append('files', passiveFile)
    try {
      setPassiveResult(await api.liveness(form))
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

      <div className="grid grid-cols-2 items-start gap-6">
        <section className="card">
          <div className="card-head">
            <div>
              <h2 className="card-title">Strategy A · Passive texture check</h2>
              <p className="card-sub">LBP histogram distance from real faces</p>
            </div>
            <ScanEye className="h-4 w-4 text-slate-400" />
          </div>
          <div className="px-5 py-4">
            <label className="flex cursor-pointer flex-col items-center gap-1.5 rounded-lg border-2 border-dashed border-line bg-canvas/50 px-4 py-6 text-center hover:bg-canvas">
              <ImageUp className="h-4 w-4 text-brand-500" />
              <span className="text-[12px] font-medium">Drop a face photo or click</span>
              <span className="text-[11px] text-muted">Single frame · printed photos and screens</span>
              <input
                type="file"
                accept="image/*"
                className="hidden"
                onChange={(event) => {
                  setPassiveFile(event.target.files?.[0] || null)
                  setPassiveResult(null)
                }}
              />
            </label>

            {passivePreview ? (
              <img
                src={passivePreview}
                alt="Liveness candidate"
                className="mt-3 max-h-52 w-full rounded-lg border border-line object-cover"
              />
            ) : null}

            <button
              onClick={runPassive}
              disabled={busy === 'passive' || !passiveFile}
              className="btn-primary mt-4 w-full"
            >
              {busy === 'passive' ? <Spinner label="Scoring texture…" /> : 'Run passive check'}
            </button>
            <Verdict result={passiveResult} />
          </div>
        </section>

        <section className="card">
          <div className="card-head">
            <div>
              <h2 className="card-title">Strategy B · Blink challenge</h2>
              <p className="card-sub">8 frames · eye-region change across time</p>
            </div>
            <Camera className="h-4 w-4 text-slate-400" />
          </div>
          <div className="px-5 py-4">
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

            <div className="my-3 flex items-center gap-2 text-[10px] uppercase tracking-wider text-slate-400">
              <span className="h-px flex-1 bg-line" /> or upload frames <span className="h-px flex-1 bg-line" />
            </div>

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
            <Verdict result={blinkResult} />
          </div>
        </section>
      </div>

      <SectionNote>
        Liveness is a risk signal, not a guarantee. The passive score is calibrated against the real
        enrollment photos on this machine; printed and screen attacks are simulated proxies until
        real spoof captures are collected. See BLOCKED.md.
      </SectionNote>
    </div>
  )
}
