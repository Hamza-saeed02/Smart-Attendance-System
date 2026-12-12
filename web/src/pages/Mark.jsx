import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  Camera,
  CameraOff,
  Check,
  CheckCircle2,
  Download,
  FileImage,
  ImageUp,
  Info,
  Plus,
  ScanFace,
  Search,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  UserPlus,
  Video,
  X,
} from 'lucide-react'
import { api } from '../api'
import { useToast } from '../components/Toast'
import {
  Confidence,
  Empty,
  Modal,
  SectionNote,
  Spinner,
  StatusBadge,
} from '../components/ui'

const fileKey = (file) => `${file.name}:${file.size}:${file.lastModified}`
const today = () => new Date().toISOString().slice(0, 10)

export default function Mark() {
  const [params] = useSearchParams()
  const { push } = useToast()
  const inputRef = useRef(null)
  const queueRef = useRef([])

  const [courses, setCourses] = useState([])
  const [sessions, setSessions] = useState([])
  const [sessionId, setSessionId] = useState(params.get('session') || '')
  const [mode, setMode] = useState(
    ['manual', 'live'].includes(params.get('mode')) ? params.get('mode') : 'photos',
  )

  const [queue, setQueue] = useState([])
  const [dragging, setDragging] = useState(false)
  const [busy, setBusy] = useState('')
  const [result, setResult] = useState(null)
  const [selectedPhoto, setSelectedPhoto] = useState(0)
  const [liveness, setLiveness] = useState(null)
  const [checkLiveness, setCheckLiveness] = useState(false)
  const [error, setError] = useState('')

  const [newSessionOpen, setNewSessionOpen] = useState(false)
  const [newCourseOpen, setNewCourseOpen] = useState(false)
  const [sessionForm, setSessionForm] = useState({
    course_id: '',
    date: today(),
    start_time: '09:00',
    room: '',
  })
  const [courseForm, setCourseForm] = useState({ code: '', title: '' })

  const [roster, setRoster] = useState(null)
  const [rosterLoading, setRosterLoading] = useState(false)
  const [search, setSearch] = useState('')
  const [addOpen, setAddOpen] = useState(false)
  const [addForm, setAddForm] = useState({ name: '', files: [] })

  // live camera mode
  const videoRef = useRef(null)
  const streamRef = useRef(null)
  const liveTimerRef = useRef(null)
  const liveBusyRef = useRef(false)
  const [liveOn, setLiveOn] = useState(false)
  const [liveSeen, setLiveSeen] = useState([])
  const [liveMarked, setLiveMarked] = useState([])
  const [liveAnnotated, setLiveAnnotated] = useState('')
  const [liveStatus, setLiveStatus] = useState('Camera off')
  const [liveAntiSpoof, setLiveAntiSpoof] = useState(true)
  const [liveBlocked, setLiveBlocked] = useState([])
  const [livePending, setLivePending] = useState([])

  const loadSessions = useCallback(async () => {
    const [courseData, sessionData] = await Promise.all([api.courses(), api.sessions()])
    setCourses(courseData)
    setSessions(sessionData)
    setSessionForm((current) => ({
      ...current,
      course_id: current.course_id || (courseData[0] ? String(courseData[0].id) : ''),
    }))
    return sessionData
  }, [])

  useEffect(() => {
    loadSessions()
      .then((data) => {
        setSessionId((current) => current || (data[0] ? String(data[0].id) : ''))
      })
      .catch((err) => setError(err.message))
  }, [loadSessions])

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

  const loadRoster = useCallback(async () => {
    if (!sessionId) return
    try {
      const data = await api.roster(sessionId)
      setRoster(data)
    } catch (err) {
      setRoster(null)
      push(err.message, 'error')
    }
  }, [sessionId, push])

  useEffect(() => {
    if (mode !== 'manual') return
    setRosterLoading(true)
    loadRoster().finally(() => setRosterLoading(false))
  }, [mode, loadRoster])

  // ---------------------------------------------------------- live camera

  const stopLive = useCallback(() => {
    if (liveTimerRef.current) {
      window.clearInterval(liveTimerRef.current)
      liveTimerRef.current = null
    }
    streamRef.current?.getTracks().forEach((track) => track.stop())
    streamRef.current = null
    setLiveOn(false)
    setLiveStatus('Camera off')
  }, [])

  useEffect(() => {
    if (mode !== 'live') stopLive()
  }, [mode, stopLive])

  useEffect(() => {
    stopLive()
    setLiveSeen([])
    setLiveMarked([])
    setLiveAnnotated('')
  }, [sessionId]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => stopLive, [stopLive])

  async function sendLiveFrame() {
    const video = videoRef.current
    if (!video || liveBusyRef.current || !sessionId) return
    liveBusyRef.current = true
    try {
      const scale = Math.min(1, 640 / (video.videoWidth || 640))
      const canvas = document.createElement('canvas')
      canvas.width = Math.round((video.videoWidth || 640) * scale)
      canvas.height = Math.round((video.videoHeight || 480) * scale)
      canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height)
      const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.85))
      if (!blob) return
      const form = new FormData()
      form.append('session_id', sessionId)
      form.append('check_liveness', String(liveAntiSpoof))
      form.append('file', new File([blob], 'live.jpg', { type: 'image/jpeg' }))
      const data = await api.liveFrame(form)
      setLiveSeen(data.seen || [])
      setLiveBlocked(data.blocked || [])
      setLivePending(data.pending || [])
      setLiveAnnotated(data.annotated || '')
      if (data.marked?.length) {
        setLiveMarked((current) => {
          const known = new Set(current.map((entry) => entry.student))
          return [...current, ...data.marked.filter((entry) => !known.has(entry.student))]
        })
        data.marked.forEach((entry) =>
          push(`${entry.student} marked present (live camera)`),
        )
        loadSessions().catch(() => {})
      }
      setLiveStatus(
        data.faces
          ? `${data.faces} face(s) in frame · ${data.seen.length} recognised · ` +
              `${data.pending?.length || 0} confirming · ${data.blocked?.length || 0} blocked as spoof · ${data.unknown} unknown`
          : 'No face in frame — stand in front of the camera',
      )
    } catch (err) {
      setLiveStatus(`Error: ${err.message}`)
    } finally {
      liveBusyRef.current = false
    }
  }

  async function startLive() {
    if (!sessionId) {
      push('Create or pick a session first', 'error')
      return
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 480 } },
        audio: false,
      })
      streamRef.current = stream
      if (videoRef.current) videoRef.current.srcObject = stream
      setLiveOn(true)
      setLiveStatus('Camera on — looking for faces…')
      if (liveTimerRef.current) window.clearInterval(liveTimerRef.current)
      liveTimerRef.current = window.setInterval(sendLiveFrame, 1200)
      window.setTimeout(sendLiveFrame, 600)
    } catch (err) {
      push(`Camera unavailable: ${err.message}`, 'error')
      setLiveStatus('Camera unavailable')
    }
  }

  // ---------------------------------------------------------------- photos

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
      loadSessions().catch(() => {})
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

  // ---------------------------------------------------------------- sessions

  async function createSessionInline(event) {
    event.preventDefault()
    if (!sessionForm.course_id) {
      push('Pick a course', 'error')
      return
    }
    setBusy('session')
    try {
      const created = await api.createSession({
        course_id: Number(sessionForm.course_id),
        date: sessionForm.date,
        start_time: sessionForm.start_time || null,
        room: sessionForm.room || null,
      })
      const data = await loadSessions()
      setSessionId(String(created.id))
      setResult(null)
      setRoster(null)
      setNewSessionOpen(false)
      push(
        `Session created · ${data.find((row) => row.id === created.id)?.course_code ?? 'course'}`,
      )
    } catch (err) {
      push(err.message, 'error')
    } finally {
      setBusy('')
    }
  }

  async function createCourseInline() {
    if (!courseForm.code.trim()) {
      push('Course code is required', 'error')
      return
    }
    setBusy('course')
    try {
      const created = await api.createCourse(courseForm)
      const data = await loadSessions()
      setSessionForm((current) => ({ ...current, course_id: String(created.id) }))
      setCourseForm({ code: '', title: '' })
      setNewCourseOpen(false)
      push(`Course ${data.find((row) => row.id === created.id)?.code ?? created.code} added`)
    } catch (err) {
      push(err.message, 'error')
    } finally {
      setBusy('')
    }
  }

  // ---------------------------------------------------------------- manual

  async function setState(student, state) {
    if (!sessionId) return
    try {
      await api.setRosterState(sessionId, student.id, state)
      await loadRoster()
      loadSessions().catch(() => {})
    } catch (err) {
      push(err.message, 'error')
    }
  }

  async function clearEntries() {
    if (!sessionId) return
    try {
      const data = await api.clearSessionMarks(sessionId)
      push(`${data.removed} entr${data.removed === 1 ? 'y' : 'ies'} cleared`)
      await loadRoster()
      loadSessions().catch(() => {})
    } catch (err) {
      push(err.message, 'error')
    }
  }

  async function addStudent(event) {
    event.preventDefault()
    if (!addForm.name.trim()) {
      push('Enter the student name', 'error')
      return
    }
    if (!session) return
    setBusy('student')
    const form = new FormData()
    form.append('name', addForm.name.trim())
    form.append('course_id', String(session.course_id))
    addForm.files.forEach((file) => form.append('files', file))
    try {
      const created = await api.createStudent(form)
      push(
        addForm.files.length
          ? `${created.name} added with ${created.templates} template(s)`
          : `${created.name} added to the roster (manual attendance only)`,
      )
      if (created.rejected?.length) {
        push(`Rejected: ${created.rejected.join(', ')}`, 'error')
      }
      setAddOpen(false)
      setAddForm({ name: '', files: [] })
      await loadRoster()
      loadSessions().catch(() => {})
    } catch (err) {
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

  const rosterRows = roster?.roster ?? []
  const filteredRoster = rosterRows.filter((student) =>
    student.name.toLowerCase().includes(search.trim().toLowerCase()),
  )

  return (
    <div className="grid grid-cols-5 gap-6">
      <div className="col-span-2 space-y-5">
        <section className="card">
          <div className="card-head">
            <div>
              <h2 className="card-title">1 · Choose session</h2>
              <p className="card-sub">Marks are written to this register</p>
            </div>
            <button
              onClick={() => setNewSessionOpen((open) => !open)}
              className="btn-ghost btn-sm"
            >
              <Plus className="h-3.5 w-3.5" /> New session
            </button>
          </div>
          <div className="px-5 py-4">
            {sessions.length === 0 ? (
              <p className="text-xs text-muted">No sessions yet — create one below.</p>
            ) : (
              <select
                value={sessionId}
                onChange={(event) => {
                  setSessionId(event.target.value)
                  setResult(null)
                  setRoster(null)
                }}
                className="field"
              >
                {sessions.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.course_code} · {item.date}
                    {item.start_time ? ` ${item.start_time.slice(0, 5)}` : ''} · {item.marks}/
                    {item.roster} marked
                  </option>
                ))}
              </select>
            )}
            {session ? (
              <div className="mt-3 flex flex-wrap gap-1.5">
                <span className="badge-slate">{session.course_title}</span>
                <span className="badge-slate">{session.room || 'No room'}</span>
                <span className="badge-slate">{session.marks} marks</span>
                <span className="badge-slate">{session.roster} on roster</span>
              </div>
            ) : null}

            {newSessionOpen ? (
              <form onSubmit={createSessionInline} className="mt-4 space-y-3 rounded-lg border border-line bg-canvas/40 p-3">
                <div>
                  <label className="label">Course</label>
                  <select
                    value={sessionForm.course_id}
                    onChange={(event) =>
                      setSessionForm({ ...sessionForm, course_id: event.target.value })
                    }
                    className="field"
                  >
                    <option value="">Select course</option>
                    {courses.map((course) => (
                      <option key={course.id} value={course.id}>
                        {course.code} — {course.title}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="label">Date</label>
                    <input
                      type="date"
                      value={sessionForm.date}
                      onChange={(event) =>
                        setSessionForm({ ...sessionForm, date: event.target.value })
                      }
                      className="field"
                    />
                  </div>
                  <div>
                    <label className="label">Start</label>
                    <input
                      type="time"
                      value={sessionForm.start_time}
                      onChange={(event) =>
                        setSessionForm({ ...sessionForm, start_time: event.target.value })
                      }
                      className="field"
                    />
                  </div>
                </div>
                <div>
                  <label className="label">Room</label>
                  <input
                    value={sessionForm.room}
                    onChange={(event) =>
                      setSessionForm({ ...sessionForm, room: event.target.value })
                    }
                    placeholder="Lab 3"
                    className="field"
                  />
                </div>
                <div className="flex items-center gap-2">
                  <button disabled={busy === 'session'} className="btn-primary btn-sm flex-1">
                    {busy === 'session' ? 'Creating…' : 'Create session'}
                  </button>
                  <button
                    type="button"
                    onClick={() => setNewCourseOpen((open) => !open)}
                    className="btn-ghost btn-sm"
                  >
                    New course
                  </button>
                </div>

                {newCourseOpen ? (
                  <div className="space-y-2 rounded-lg border border-line bg-white p-2.5">
                    <input
                      value={courseForm.code}
                      onChange={(event) =>
                        setCourseForm({ ...courseForm, code: event.target.value })
                      }
                      placeholder="Code, e.g. DAA"
                      className="field text-xs uppercase"
                    />
                    <input
                      value={courseForm.title}
                      onChange={(event) =>
                        setCourseForm({ ...courseForm, title: event.target.value })
                      }
                      placeholder="Title, e.g. Design and Analysis of Algorithms"
                      className="field text-xs"
                    />
                    <button
                      type="button"
                      onClick={createCourseInline}
                      disabled={busy === 'course'}
                      className="btn-ghost btn-sm w-full"
                    >
                      {busy === 'course' ? 'Creating…' : 'Add course and select it'}
                    </button>
                  </div>
                ) : null}
              </form>
            ) : null}
          </div>
        </section>

        <section className="card">
          <div className="card-head">
            <div>
              <h2 className="card-title">2 · Attendance mode</h2>
              <p className="card-sub">Photo recognition or the class register</p>
            </div>
          </div>
          <div className="px-5 py-4">
            <div className="mb-4 grid grid-cols-3 gap-1 rounded-lg bg-canvas p-1">
              <button
                onClick={() => setMode('photos')}
                className={`rounded-md px-3 py-1.5 text-[12px] font-medium transition-colors ${
                  mode === 'photos'
                    ? 'bg-white text-ink shadow-sm'
                    : 'text-slate-500 hover:text-ink'
                }`}
              >
                <ScanFace className="mr-1 inline h-3.5 w-3.5" /> Photos
              </button>
              <button
                onClick={() => setMode('live')}
                className={`rounded-md px-3 py-1.5 text-[12px] font-medium transition-colors ${
                  mode === 'live'
                    ? 'bg-white text-ink shadow-sm'
                    : 'text-slate-500 hover:text-ink'
                }`}
              >
                <Video className="mr-1 inline h-3.5 w-3.5" /> Live camera
              </button>
              <button
                onClick={() => setMode('manual')}
                className={`rounded-md px-3 py-1.5 text-[12px] font-medium transition-colors ${
                  mode === 'manual'
                    ? 'bg-white text-ink shadow-sm'
                    : 'text-slate-500 hover:text-ink'
                }`}
              >
                <UserPlus className="mr-1 inline h-3.5 w-3.5" /> Manual
              </button>
            </div>

            {mode === 'photos' ? (
              <>
                {session && session.roster === 0 ? (
                  <div className="mb-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2.5 text-[11px] leading-snug text-amber-800">
                    No students on {session.course_code}&apos;s roster yet, so there is nothing to
                    match. Add students in{' '}
                    <button
                      onClick={() => setMode('manual')}
                      className="font-semibold underline underline-offset-2"
                    >
                      Manual mode
                    </button>{' '}
                    or on the Students page.
                  </div>
                ) : null}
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
                    dragging
                      ? 'border-brand-500 bg-brand-50'
                      : 'border-line bg-canvas/50 hover:bg-canvas'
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
                    <div className="mb-2 flex items-center justify-between">
                      <p className="text-[11px] font-medium uppercase tracking-wide text-muted">
                        {queue.length} photo{queue.length === 1 ? '' : 's'} queued
                      </p>
                      <button onClick={clearFiles} className="text-[11px] text-slate-500 hover:text-red-600">
                        Clear all
                      </button>
                    </div>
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
                            <p className="truncate text-[12px] font-medium text-ink">
                              {item.file.name}
                            </p>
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

                {liveness?.length ? (
                  <div className="mt-4 rounded-lg border border-line p-3">
                    <p className="text-[12px] font-medium">Liveness check</p>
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
                              {item.verdict} · score {Number(item.score).toFixed(3)}
                            </span>
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
              </>
            ) : mode === 'live' ? (
              <div className="space-y-3">
                <p className="text-[12px] leading-relaxed text-muted">
                  Start the camera and enrolled students are marked as soon as they appear in
                  frame. Only students on this course&apos;s roster can be matched. One frame is
                  checked about every second; a student is marked once per session.
                </p>
                <label className="flex items-start gap-2 rounded-lg border border-line px-3 py-2.5">
                  <input
                    type="checkbox"
                    checked={liveAntiSpoof}
                    onChange={(event) => setLiveAntiSpoof(event.target.checked)}
                    className="mt-0.5 h-3.5 w-3.5 accent-indigo-600"
                  />
                  <span className="text-[12px] leading-snug text-slate-600">
                    Anti-spoof check
                    <span className="block text-[11px] text-muted">
                      Printed photos and phone screens are blocked and never marked. A real face
                      needs two consecutive live frames (about 2 seconds).
                    </span>
                  </span>
                </label>
                {liveOn ? (
                  <button onClick={stopLive} className="btn-ghost w-full">
                    <CameraOff className="h-4 w-4" /> Stop camera
                  </button>
                ) : (
                  <button onClick={startLive} className="btn-primary w-full">
                    <Camera className="h-4 w-4" /> Start camera
                  </button>
                )}
                <p className="rounded-lg border border-line bg-canvas/50 px-3 py-2 text-[11px] text-slate-600">
                  {liveStatus}
                </p>
                {liveSeen.length ? (
                  <div>
                    <p className="mb-1.5 text-[11px] font-medium uppercase tracking-wide text-muted">
                      Recognised in the latest frame
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {liveSeen.map((entry, index) => (
                        <span key={`${entry.student}-${index}`} className="badge-green">
                          {entry.student} · {entry.confidence.toFixed(2)}
                        </span>
                      ))}
                    </div>
                  </div>
                ) : null}
                {livePending.length ? (
                  <div>
                    <p className="mb-1.5 text-[11px] font-medium uppercase tracking-wide text-muted">
                      Confirming (one more live frame needed)
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {livePending.map((entry, index) => (
                        <span key={`${entry.student}-${index}`} className="badge-amber">
                          {entry.student} · {entry.confidence.toFixed(2)}
                        </span>
                      ))}
                    </div>
                  </div>
                ) : null}
                {liveBlocked.length ? (
                  <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2.5">
                    <p className="mb-1.5 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-red-700">
                      <ShieldAlert className="h-3.5 w-3.5" /> Blocked as spoof — not marked
                    </p>
                    <ul className="space-y-1 text-[12px] text-red-800">
                      {liveBlocked.map((entry, index) => (
                        <li key={`${entry.student}-${index}`}>
                          <span className="capitalize">{entry.student}</span>
                          {entry.suspected_source ? ` · ${entry.suspected_source}` : ''}
                          {entry.fas ? ` · neural P(spoof) ${entry.fas.p_spoof.toFixed(2)}` : ''}
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
                {liveMarked.length ? (
                  <div>
                    <p className="mb-1.5 text-[11px] font-medium uppercase tracking-wide text-muted">
                      Marked by this camera session
                    </p>
                    <ul className="space-y-1 text-[12px] text-slate-700">
                      {liveMarked.map((entry) => (
                        <li key={entry.student} className="flex items-center gap-1.5">
                          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />{' '}
                          <span className="capitalize">{entry.student}</span>
                          <Confidence value={entry.confidence} />
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
              </div>
            ) : (
              <div className="space-y-3">
                <p className="text-[12px] leading-relaxed text-muted">
                  Mark students present or absent in the register on the right. Only students on
                  this course&apos;s roster are shown — a student from another course cannot be
                  marked here.
                </p>
                <button onClick={() => setAddOpen(true)} className="btn-primary w-full">
                  <UserPlus className="h-4 w-4" /> Add student to this class
                </button>
                <button
                  onClick={clearEntries}
                  disabled={!sessionId || !session?.marks}
                  className="btn-ghost w-full"
                >
                  <Trash2 className="h-4 w-4" /> Clear entries in this session
                </button>
                <p className="text-[11px] leading-snug text-muted">
                  Adding a student without photos enrolls them for manual attendance only; the
                  face pipeline never matches them.
                </p>
              </div>
            )}
          </div>
        </section>
      </div>

      {mode === 'live' ? (
        <section className="card col-span-3">
          <div className="card-head">
            <div>
              <h2 className="card-title">Live camera</h2>
              <p className="card-sub">Enrolled students are marked when they appear in frame</p>
            </div>
            {session ? (
              <a href={api.csvUrl(session.id)} className="btn-ghost btn-sm">
                <Download className="h-3.5 w-3.5" /> CSV
              </a>
            ) : null}
          </div>
          <div className="px-5 py-5">
            <div className="relative overflow-hidden rounded-lg border border-line bg-slate-900">
              <video
                ref={videoRef}
                autoPlay
                muted
                playsInline
                className="aspect-video w-full -scale-x-100 object-cover"
              />
              {!liveOn ? (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-1 text-slate-400">
                  <CameraOff className="h-6 w-6" />
                  <span className="text-xs">Camera off — press Start camera on the left</span>
                </div>
              ) : null}
            </div>
            <p className="mt-3 text-[12px] text-slate-600">{liveStatus}</p>
            {liveAnnotated ? (
              <div className="mt-3">
                <p className="mb-1.5 text-[11px] font-medium uppercase tracking-wide text-muted">
                  Latest checked frame (green = recognised, red = unknown)
                </p>
                <div className="overflow-hidden rounded-lg border border-line bg-slate-900">
                  <img
                    src={`data:image/jpeg;base64,${liveAnnotated}`}
                    alt="Latest live camera frame with recognition boxes"
                    className="w-full"
                  />
                </div>
              </div>
            ) : null}
          </div>
        </section>
      ) : mode === 'photos' ? (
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
                    {markedRows.length === 0 &&
                    duplicateRows.length === 0 &&
                    result.unknown === 0 ? (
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
                  Register updated for{' '}
                  {session ? `${session.course_code} ${session.date}` : 'this session'}.
                </p>
              ) : null}
            </div>
          )}
        </section>
      ) : (
        <section className="card col-span-3">
          <div className="card-head">
            <div>
              <h2 className="card-title">Class register</h2>
              <p className="card-sub">
                {roster
                  ? `${roster.present} present · ${roster.absent} absent · ${roster.roster.length} on roster`
                  : `Students enrolled in ${session?.course_code ?? 'this course'}`}
              </p>
            </div>
            <div className="flex items-center gap-2">
              {session ? (
                <a href={api.csvUrl(session.id)} className="btn-ghost btn-sm">
                  <Download className="h-3.5 w-3.5" /> CSV
                </a>
              ) : null}
            </div>
          </div>

          <div className="px-5 py-4">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
              <input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Find a student…"
                className="field pl-8"
              />
            </div>

            {rosterLoading ? (
              <div className="py-10 text-center">
                <Spinner label="Loading roster" />
              </div>
            ) : filteredRoster.length === 0 ? (
              <Empty
                title={rosterRows.length ? 'No match' : 'Nobody on this roster yet'}
                hint={
                  rosterRows.length
                    ? 'Try a different name.'
                    : 'Add a student on the left — photos are optional.'
                }
                icon={UserPlus}
              />
            ) : (
              <ul className="mt-3 max-h-[34rem] divide-y divide-line overflow-y-auto scrollbar-thin">
                {filteredRoster.map((student) => {
                  const present = ['ok', 'review', 'manual'].includes(student.state)
                  return (
                    <li key={student.id} className="flex items-center gap-2 py-2">
                      <div className="min-w-0 flex-1">
                        <p className="flex items-center gap-2 truncate text-[13px] font-medium capitalize text-ink">
                          {student.name}
                          {student.state === 'review' ? (
                            <span className="badge-amber">Needs review</span>
                          ) : null}
                        </p>
                        <p className="text-[11px] text-muted">
                          {student.templates
                            ? `${student.templates} template${student.templates === 1 ? '' : 's'}`
                            : 'manual only · no photos'}
                        </p>
                      </div>
                      <div className="flex overflow-hidden rounded-md border border-line">
                        <button
                          onClick={() => setState(student, 'present')}
                          title="Mark present"
                          className={`inline-flex items-center gap-1 px-2.5 py-1.5 text-[11px] font-medium transition-colors ${
                            present
                              ? 'bg-emerald-600 text-white'
                              : 'bg-white text-slate-600 hover:bg-emerald-50 hover:text-emerald-700'
                          }`}
                        >
                          <Check className="h-3.5 w-3.5" /> Present
                        </button>
                        <button
                          onClick={() => setState(student, 'absent')}
                          title="Mark absent"
                          className={`inline-flex items-center gap-1 border-l border-line px-2.5 py-1.5 text-[11px] font-medium transition-colors ${
                            student.state === 'absent'
                              ? 'bg-red-600 text-white'
                              : 'bg-white text-slate-600 hover:bg-red-50 hover:text-red-700'
                          }`}
                        >
                          <X className="h-3.5 w-3.5" /> Absent
                        </button>
                      </div>
                      <button
                        onClick={() => setState(student, 'clear')}
                        disabled={!student.mark_id}
                        title={student.mark_id ? 'Clear this entry' : 'No entry to clear'}
                        className="flex h-7 w-7 items-center justify-center rounded-full text-slate-400 hover:bg-canvas hover:text-slate-700 disabled:opacity-30"
                        aria-label={`Clear ${student.name}`}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </li>
                  )
                })}
              </ul>
            )}
          </div>
        </section>
      )}

      <div className="col-span-5">
        <SectionNote>
          Recognition only compares faces of students on the selected course&apos;s roster, so a
          student enrolled in another subject is reported as unknown here. Scores below 0.48 are
          unknown; 0.48–0.55 is marked but flagged for review. Manual and absent entries are stored
          with their own status and audit-logged.
        </SectionNote>
      </div>

      {addOpen ? (
        <Modal
          title={`Add student · ${session?.course_code ?? 'class'}`}
          subtitle="Photos are optional — leave them empty for manual attendance only"
          onClose={() => setAddOpen(false)}
          footer={
            <div className="flex justify-end gap-2">
              <button onClick={() => setAddOpen(false)} className="btn-ghost">
                Cancel
              </button>
              <button onClick={addStudent} disabled={busy === 'student'} className="btn-primary">
                {busy === 'student' ? 'Adding…' : 'Add to class'}
              </button>
            </div>
          }
        >
          <form onSubmit={addStudent} className="space-y-4">
            <div>
              <label className="label">Student name</label>
              <input
                value={addForm.name}
                onChange={(event) => setAddForm({ ...addForm, name: event.target.value })}
                placeholder="e.g. sana_khan"
                className="field"
                autoFocus
              />
              <p className="mt-1 text-[11px] text-muted">
                Added to {session?.course_code ?? 'this course'} only — not to other courses.
              </p>
            </div>
            <div>
              <label className="label">Face photos (optional)</label>
              <input
                type="file"
                accept="image/*"
                multiple
                onChange={(event) =>
                  setAddForm({ ...addForm, files: Array.from(event.target.files || []) })
                }
                className="block w-full text-[12px] text-slate-600 file:mr-3 file:rounded-md file:border-0 file:bg-brand-50 file:px-3 file:py-1.5 file:text-[12px] file:font-medium file:text-brand-700"
              />
              {addForm.files.length ? (
                <p className="mt-1 text-[11px] text-muted">
                  {addForm.files.length} photo(s) selected
                </p>
              ) : (
                <p className="mt-1 text-[11px] text-muted">
                  No photos → the student appears in the register and is marked manually.
                </p>
              )}
            </div>
          </form>
        </Modal>
      ) : null}
    </div>
  )
}
