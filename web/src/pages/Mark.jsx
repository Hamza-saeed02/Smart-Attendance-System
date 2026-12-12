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

const fileKey = (file) => `${file.name}:${file.size}:${file.lastModified}`

export default function Mark() {
  const [params] = useSearchParams()
  const { push } = useToast()
  const inputRef = useRef(null)
  const queueRef = useRef([])

  const [sessions, setSessions] = useState([])
  const [sessionId, setSessionId] = useState(params.get('session') || '')
  const [queue, setQueue] = useState([])
  const [dragging, setDragging] = useState(false)
  const [busy, setBusy] = useState('')
  const [result, setResult] = useState(null)
  const [selectedPhoto, setSelectedPhoto] = useState(0)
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
    queueRef.current = queue
  }, [queue])

  useEffect(
    () => () => {
      queueRef.current.forEach((item) => URL.revokeObjectURL(item.url))
    },
    [],
  )

  const session = useMemo(
    () => sessions.find((item) => String(item.id) === String(sessionId)),
    [sessions, sessionId],
  )

  function addFiles(list) {
    const picked = Array.from(list || []).filter((file) => file.type.startsWith('image/'))
    if (!picked.length) {
      push('Those files are not images', 'error')
      return
    }
    const seen = new Set(queue.map((item) => fileKey(item.file)))
    const fresh = picked
      .filter((file) => !seen.has(fileKey(file)))
      .map((file) => ({
        id: `${fileKey(file)}-${Math.random().toString(36).slice(2, 7)}`,
        file,
        url: URL.createObjectURL(file),
      }))
    if (!fresh.length) {
      push('Those photos are already in the list', 'error')
      return
    }
    setQueue([...queue, ...fresh])
    setResult(null)
    setLiveness(null)
    setError('')
  }

  function removeFile(id) {
    const item = queue.find((entry) => entry.id === id)
    if (item) URL.revokeObjectURL(item.url)
    setQueue(queue.filter((entry) => entry.id !== id))
    setResult(null)
    setLiveness(null)
  }

  function clearFiles() {
    queue.forEach((item) => URL.revokeObjectURL(item.url))
    setQueue([])
    setResult(null)
    setLiveness(null)
  }

  async function runMark() {
    if (!sessionId) {
      push('Create a session first', 'error')
      return
    }
    if (!queue.length) {
      push('Choose at least one class photo', 'error')
      return
    }

    setBusy('marking')
    setError('')
    setResult(null)
    setSelectedPhoto(0)

    try {
      let allowed = queue
      if (checkLiveness) {
        const verdicts = []
        try {
          for (const item of queue) {
            const form = new FormData()
            form.append('files', item.file)
            const verdict = await api.liveness(form)
            verdicts.push({ name: item.file.name, ...verdict })
          }
          setLiveness(verdicts)
          allowed = queue.filter((_, index) => verdicts[index].verdict !== 'spoof')
          const skipped = queue.length - allowed.length
          if (!allowed.length) {
            push('Every photo was flagged as spoof — nothing was marked.', 'error')
            setBusy('')
            return
          }
          if (skipped) {
            push(`${skipped} photo(s) skipped: liveness flagged them as spoof.`, 'error')
          }
        } catch (liveError) {
          if (!/501|not installed/i.test(liveError.message)) throw liveError
          push('Liveness module not available — marking without it.', 'error')
          setLiveness(null)
        }
      }

      const form = new FormData()
      form.append('session_id', sessionId)
      allowed.forEach((item) => form.append('files', item.file))
      const data = await api.mark(form)
      setResult(data)
      setSelectedPhoto(Math.max(0, (data.photos?.length ?? 1) - 1))
      if (data.marked.length) {
        push(`${data.marked.length} student(s) marked present`)
      } else if (data.duplicates.length) {
        push('Everyone in these photos is already marked')
      } else {
        push('No enrolled student recognised in these photos', 'error')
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
  const photos = result?.photos ?? []
  const activePhoto = photos[selectedPhoto]
  const annotated = activePhoto?.annotated ?? result?.annotated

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
              <h2 className="card-title">2 · Upload class photos</h2>
              <p className="card-sub">Add one or more · faces should be at least 60 px wide</p>
            </div>
            {queue.length ? (
              <button onClick={clearFiles} className="btn-ghost btn-sm">
                Clear all
              </button>
            ) : null}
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
                addFiles(event.dataTransfer.files)
              }}
              onClick={() => inputRef.current?.click()}
              className={`flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed px-4 py-7 text-center transition-colors ${
                dragging ? 'border-brand-500 bg-brand-50' : 'border-line bg-canvas/50 hover:bg-canvas'
              }`}
            >
              <div className="flex h-10 w-10 items-center justify-center rounded-full bg-white shadow-sm">
                <ImageUp className="h-4.5 w-4.5 text-brand-500" />
              </div>
              <p className="text-[13px] font-medium text-ink">
                Drop photos here, or click to browse
              </p>
              <p className="text-[11px] text-muted">
                JPG or PNG · multiple files allowed · sent to the local API only
              </p>
              <input
                ref={inputRef}
                type="file"
                accept="image/*"
                multiple
                className="hidden"
                onChange={(event) => {
                  addFiles(event.target.files)
                  event.target.value = ''
                }}
              />
            </div>

            {queue.length ? (
              <div className="mt-4">
                <p className="mb-2 text-[11px] font-medium uppercase tracking-wide text-muted">
                  {queue.length} photo{queue.length === 1 ? '' : 's'} queued
                </p>
                <ul className="space-y-2">
                  {queue.map((item) => (
                    <li
                      key={item.id}
                      className="flex items-center gap-3 rounded-lg border border-line bg-white p-2"
                    >
                      <img
                        src={item.url}
                        alt={item.file.name}
                        className="h-12 w-16 shrink-0 rounded object-cover"
                      />
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-[12px] font-medium text-ink">{item.file.name}</p>
                        <p className="text-[11px] text-muted">
                          {(item.file.size / 1024).toFixed(0)} KB
                        </p>
                      </div>
                      <button
                        onClick={() => removeFile(item.id)}
                        className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-slate-500 hover:bg-red-50 hover:text-red-600"
                        aria-label={`Remove ${item.file.name}`}
                        title="Remove photo"
                      >
                        <X className="h-4 w-4" />
                      </button>
                    </li>
                  ))}
                </ul>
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
                  Checks every photo; those flagged as spoof are skipped.
                </span>
              </span>
            </label>

            <button
              onClick={runMark}
              disabled={busy === 'marking' || !queue.length}
              className="btn-primary mt-4 w-full"
            >
              {busy === 'marking' ? (
                <Spinner
                  label={
                    queue.length > 1
                      ? `Detecting and matching ${queue.length} photos…`
                      : 'Detecting and matching faces…'
                  }
                />
              ) : (
                <>
                  <ScanFace className="h-4 w-4" />
                  {queue.length > 1 ? `Mark ${queue.length} photos` : 'Mark attendance'}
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

        {liveness?.length ? (
          <section className="card p-4">
            <p className="text-[13px] font-medium">Liveness check</p>
            <ul className="mt-2 space-y-1.5">
              {liveness.map((item) => (
                <li key={item.name} className="flex items-start gap-2 text-[11px]">
                  {item.verdict === 'live' ? (
                    <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" />
                  ) : (
                    <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-red-600" />
                  )}
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-slate-700">{item.name}</span>
                    <span className="text-muted">
                      {item.verdict} · score {Number(item.score).toFixed(3)} · {item.strategy}
                    </span>
                  </span>
                </li>
              ))}
            </ul>
            <p className="mt-2 text-[11px] text-muted">
              Liveness is a signal, not a guarantee. Spoof-flagged photos are not marked.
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
            hint="Add class photos and press Mark attendance. Results appear here with an annotated image per photo."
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

            {photos.length > 1 ? (
              <div className="mt-4 flex flex-wrap gap-1.5">
                {photos.map((photo, index) => (
                  <button
                    key={`${photo.name}-${index}`}
                    onClick={() => setSelectedPhoto(index)}
                    className={`max-w-[14rem] truncate rounded-full border px-3 py-1 text-[11px] transition-colors ${
                      index === selectedPhoto
                        ? 'border-brand-500 bg-brand-50 text-brand-700'
                        : 'border-line bg-white text-slate-600 hover:bg-canvas'
                    }`}
                    title={photo.name}
                  >
                    {photo.name} · {photo.faces} faces
                  </button>
                ))}
              </div>
            ) : null}

            {activePhoto ? (
              <p className="mt-3 flex items-center gap-1.5 truncate text-[11px] text-muted">
                <FileImage className="h-3 w-3 shrink-0" />
                {activePhoto.name} · {activePhoto.faces} faces ·{' '}
                {activePhoto.marked.length} new · {activePhoto.duplicates.length} already marked ·{' '}
                {activePhoto.unknown} unknown
              </p>
            ) : null}

            {annotated ? (
              <div className="mt-3 overflow-hidden rounded-lg border border-line bg-slate-900">
                <img
                  src={`data:image/jpeg;base64,${annotated}`}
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
                  {markedRows.map((row, index) => (
                    <tr key={`m-${row.student}-${row.photo}-${index}`} className="border-t border-line">
                      <td className="td capitalize">{row.student}</td>
                      <td className="td">
                        <Confidence value={row.confidence} />
                      </td>
                      <td className="td">
                        <StatusBadge status={row.status} />
                      </td>
                    </tr>
                  ))}
                  {duplicateRows.map((row, index) => (
                    <tr
                      key={`d-${row.student}-${row.photo}-${index}`}
                      className="border-t border-line bg-canvas/30"
                    >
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
                        No faces detected in these photos.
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
