import { useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  CheckCircle2,
  Download,
  FileImage,
  ImageUp,
  Info,
  ScanFace,
  ShieldAlert,
  ShieldCheck,
  X,
} from 'lucide-react'
import { api } from '../api'
import { useToast } from '../components/Toast'
import { Confidence, Empty, SectionNote, Spinner, StatusBadge } from '../components/ui'

export default function Mark() {
  const [params] = useSearchParams()
  const { push } = useToast()
  const inputRef = useRef(null)

  const [sessions, setSessions] = useState([])
  const [sessionId, setSessionId] = useState(params.get('session') || '')
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState('')
  const [dragging, setDragging] = useState(false)
  const [busy, setBusy] = useState('')
  const [result, setResult] = useState(null)
  const [liveness, setLiveness] = useState(null)
  const [checkLiveness, setCheckLiveness] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    api
      .sessions()
      .then((data) => {
        setSessions(data)
        if (!sessionId && data.length) setSessionId(String(data[0].id))
      })
      .catch((err) => setError(err.message))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    if (!file) {
      setPreview('')
      return undefined
    }
    const url = URL.createObjectURL(file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  const session = useMemo(
    () => sessions.find((item) => String(item.id) === String(sessionId)),
    [sessions, sessionId],
  )

  function pickFile(next) {
    if (!next) return
    if (!next.type.startsWith('image/')) {
      push('That file is not an image', 'error')
      return
    }
    setFile(next)
    setResult(null)
    setLiveness(null)
    setError('')
  }

  async function runMark() {
    if (!sessionId) {
      push('Create a session first', 'error')
      return
    }
    if (!file) {
      push('Choose a class photo', 'error')
      return
    }

    setBusy('marking')
    setError('')
    setResult(null)

    try {
      if (checkLiveness) {
        const form = new FormData()
        form.append('files', file)
        try {
          const verdict = await api.liveness(form)
          setLiveness(verdict)
          if (verdict.verdict === 'spoof') {
            push(`Liveness rejected the photo (${verdict.verdict}, score ${verdict.score}).`, 'error')
            setBusy('')
            return
          }
        } catch (liveError) {
          if (!/501|not installed/i.test(liveError.message)) throw liveError
          push('Liveness module not available — marking without it.', 'error')
        }
      }

      const form = new FormData()
      form.append('session_id', sessionId)
      form.append('file', file)
      const data = await api.mark(form)
      setResult(data)
      if (data.marked.length) {
        push(`${data.marked.length} student(s) marked present`)
      } else if (data.duplicates.length) {
        push('Everyone in this photo is already marked')
      } else {
        push('No enrolled student recognised in this photo', 'error')
      }
    } catch (err) {
      setError(err.message)
      push(err.message, 'error')
    } finally {
      setBusy('')
    }
  }

  const markedRows = result?.marked ?? []
  const duplicateRows = result?.duplicates ?? []

  return (
    <div className="grid grid-cols-5 gap-6">
      <div className="col-span-2 space-y-5">
        <section className="card">
          <div className="card-head">
            <div>
              <h2 className="card-title">1 · Choose session</h2>
              <p className="card-sub">Marks are written to this register</p>
            </div>
          </div>
          <div className="px-5 py-4">
            {sessions.length === 0 ? (
              <p className="text-xs text-muted">
                No sessions. Create one on the Courses &amp; sessions page.
              </p>
            ) : (
              <select
                value={sessionId}
                onChange={(event) => {
                  setSessionId(event.target.value)
                  setResult(null)
                }}
                className="field"
              >
                {sessions.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.course_code} · {item.date}
                    {item.start_time ? ` ${item.start_time.slice(0, 5)}` : ''} · {item.marks} marked
                  </option>
                ))}
              </select>
            )}
            {session ? (
              <div className="mt-3 flex flex-wrap gap-1.5">
                <span className="badge-slate">{session.course_title}</span>
                <span className="badge-slate">{session.room || 'No room'}</span>
                <span className="badge-slate">{session.marks} marks</span>
              </div>
            ) : null}
          </div>
        </section>

        <section className="card">
          <div className="card-head">
            <div>
              <h2 className="card-title">2 · Upload class photo</h2>
              <p className="card-sub">JPG or PNG · faces should be at least 60 px wide</p>
            </div>
          </div>
          <div className="px-5 py-4">
            <div
              onDragOver={(event) => {
                event.preventDefault()
                setDragging(true)
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(event) => {
                event.preventDefault()
                setDragging(false)
                pickFile(event.dataTransfer.files?.[0])
              }}
              onClick={() => inputRef.current?.click()}
              className={`flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed px-4 py-8 text-center transition-colors ${
                dragging ? 'border-brand-500 bg-brand-50' : 'border-line bg-canvas/50 hover:bg-canvas'
              }`}
            >
              <div className="flex h-10 w-10 items-center justify-center rounded-full bg-white shadow-sm">
                <ImageUp className="h-4.5 w-4.5 text-brand-500" />
              </div>
              <p className="text-[13px] font-medium text-ink">
                Drop a photo here, or click to browse
              </p>
              <p className="text-[11px] text-muted">The photo is sent to the local API only</p>
              <input
                ref={inputRef}
                type="file"
                accept="image/*"
                className="hidden"
                onChange={(event) => pickFile(event.target.files?.[0])}
              />
            </div>

            {preview ? (
              <div className="mt-4">
                <div className="relative overflow-hidden rounded-lg border border-line">
                  <img src={preview} alt="Selected class" className="max-h-56 w-full object-cover" />
                  <button
                    onClick={() => {
                      setFile(null)
                      setResult(null)
                      setLiveness(null)
                    }}
                    className="absolute right-2 top-2 flex h-7 w-7 items-center justify-center rounded-full bg-white/90 text-slate-600 shadow hover:text-red-600"
                    aria-label="Remove photo"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
                <p className="mt-2 flex items-center gap-1.5 truncate text-[11px] text-muted">
                  <FileImage className="h-3 w-3 shrink-0" />
                  {file.name} · {(file.size / 1024).toFixed(0)} KB
                </p>
              </div>
            ) : null}

            <label className="mt-4 flex items-start gap-2 rounded-lg border border-line px-3 py-2.5">
              <input
                type="checkbox"
                checked={checkLiveness}
                onChange={(event) => setCheckLiveness(event.target.checked)}
                className="mt-0.5 h-3.5 w-3.5 accent-indigo-600"
              />
              <span className="text-[12px] leading-snug text-slate-600">
                Run liveness check first
                <span className="block text-[11px] text-muted">
                  Rejects printed photos and replayed screens before marking.
                </span>
              </span>
            </label>

            <button onClick={runMark} disabled={busy === 'marking' || !file} className="btn-primary mt-4 w-full">
              {busy === 'marking' ? (
                <Spinner label="Detecting and matching faces…" />
              ) : (
                <>
                  <ScanFace className="h-4 w-4" /> Mark attendance
                </>
              )}
            </button>

            {error ? (
              <p className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-[12px] text-red-700">
                {error}
              </p>
            ) : null}
          </div>
        </section>

        {liveness ? (
          <section className="card p-4">
            <div className="flex items-center gap-2">
              {liveness.verdict === 'live' ? (
                <ShieldCheck className="h-4 w-4 text-emerald-600" />
              ) : (
                <ShieldAlert className="h-4 w-4 text-red-600" />
              )}
              <p className="text-[13px] font-medium">
                Liveness: {liveness.verdict}
                <span className="ml-2 font-mono text-xs text-muted">
                  score {Number(liveness.score).toFixed(3)}
                </span>
              </p>
            </div>
            <p className="mt-1 text-[11px] text-muted">
              Strategy: {liveness.strategy} · {liveness.detail}
            </p>
          </section>
        ) : null}
      </div>

      <section className="card col-span-3">
        <div className="card-head">
          <div>
            <h2 className="card-title">3 · Recognition result</h2>
            <p className="card-sub">Green boxes are matched students, red are unknown</p>
          </div>
          {session ? (
            <a href={api.csvUrl(session.id)} className="btn-ghost btn-sm">
              <Download className="h-3.5 w-3.5" /> CSV
            </a>
          ) : null}
        </div>

        {!result ? (
          <Empty
            title="No photo processed yet"
            hint="Upload a class photo and press Mark attendance. Results appear here with an annotated image."
            icon={ScanFace}
          />
        ) : (
          <div className="px-5 py-5">
            <div className="grid grid-cols-4 gap-3">
              {[
                ['Faces detected', result.faces, 'text-ink'],
                ['Marked now', result.marked.length, 'text-emerald-600'],
                ['Already marked', result.duplicates.length, 'text-amber-600'],
                ['Unknown faces', result.unknown, 'text-red-600'],
              ].map(([label, value, tone]) => (
                <div key={label} className="rounded-lg border border-line bg-canvas/50 px-3 py-2.5">
                  <p className="text-[11px] text-muted">{label}</p>
                  <p className={`mt-0.5 text-xl font-semibold ${tone}`}>{value}</p>
                </div>
              ))}
            </div>

            {result.annotated ? (
              <div className="mt-4 overflow-hidden rounded-lg border border-line bg-slate-900">
                <img
                  src={`data:image/jpeg;base64,${result.annotated}`}
                  alt="Annotated recognition result"
                  className="w-full"
                />
              </div>
            ) : null}

            <div className="mt-4 overflow-hidden rounded-lg border border-line">
              <table className="w-full border-collapse">
                <thead className="bg-canvas/60">
                  <tr>
                    <th className="th">Student</th>
                    <th className="th">Confidence</th>
                    <th className="th">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {markedRows.map((row) => (
                    <tr key={`m-${row.student}`} className="border-t border-line">
                      <td className="td capitalize">{row.student}</td>
                      <td className="td">
                        <Confidence value={row.confidence} />
                      </td>
                      <td className="td">
                        <StatusBadge status={row.status} />
                      </td>
                    </tr>
                  ))}
                  {duplicateRows.map((row) => (
                    <tr key={`d-${row.student}`} className="border-t border-line bg-canvas/30">
                      <td className="td capitalize">{row.student}</td>
                      <td className="td">
                        <Confidence value={row.confidence} />
                      </td>
                      <td className="td">
                        <span className="badge-slate">Already marked</span>
                      </td>
                    </tr>
                  ))}
                  {result.unknown > 0 ? (
                    <tr className="border-t border-line bg-red-50/40">
                      <td className="td text-red-700">Unknown faces</td>
                      <td className="td text-red-700">below 0.48</td>
                      <td className="td">
                        <span className="badge-red">Not marked · {result.unknown}</span>
                      </td>
                    </tr>
                  ) : null}
                  {markedRows.length === 0 && duplicateRows.length === 0 && result.unknown === 0 ? (
                    <tr>
                      <td colSpan={3} className="td text-center text-muted">
                        No faces detected in this photo.
                      </td>
                    </tr>
                  ) : null}
                </tbody>
              </table>
            </div>

            {result.duplicates.length > 0 ? (
              <p className="mt-3 flex items-start gap-1.5 text-[11px] leading-relaxed text-muted">
                <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                Duplicate uploads are ignored: a student can only be marked once per session.
              </p>
            ) : null}

            {result.marked.length > 0 ? (
              <p className="mt-3 flex items-center gap-1.5 text-[12px] text-emerald-700">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Register updated for {session ? `${session.course_code} ${session.date}` : 'this session'}.
              </p>
            ) : null}
          </div>
        )}
      </section>

      <div className="col-span-5">
        <SectionNote>
          Matching uses cosine similarity between SFace embeddings. Scores below 0.48 are reported
          as unknown rather than forced onto the closest student; 0.48–0.55 is marked but flagged
          for review.
        </SectionNote>
      </div>
    </div>
  )
}
