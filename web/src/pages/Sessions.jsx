import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUpRight, CalendarPlus, Eraser, Plus, Trash2 } from 'lucide-react'
import { api } from '../api'
import { useToast } from '../components/Toast'
import { Empty, SectionNote, Spinner } from '../components/ui'

export default function Sessions() {
  const { push } = useToast()
  const [courses, setCourses] = useState([])
  const [sessions, setSessions] = useState([])
  const [loading, setLoading] = useState(true)
  const [courseForm, setCourseForm] = useState({ code: '', title: '', teacher: '' })
  const [courseOpen, setCourseOpen] = useState(false)
  const [sessionForm, setSessionForm] = useState({
    course_id: '',
    date: new Date().toISOString().slice(0, 10),
    start_time: '09:00',
    room: '',
  })
  const [busy, setBusy] = useState('')

  const load = useCallback(() => {
    setLoading(true)
    Promise.all([api.courses(), api.sessions()])
      .then(([courseData, sessionData]) => {
        setCourses(courseData)
        setSessions(sessionData)
        setSessionForm((current) => ({
          ...current,
          course_id: current.course_id || (courseData[0] ? String(courseData[0].id) : ''),
        }))
      })
      .catch((err) => push(err.message, 'error'))
      .finally(() => setLoading(false))
  }, [push])

  useEffect(() => {
    load()
  }, [load])

  async function addCourse(event) {
    event.preventDefault()
    if (!courseForm.code.trim()) {
      push('Course code is required', 'error')
      return
    }
    setBusy('course')
    try {
      const created = await api.createCourse(courseForm)
      push(`Course ${courseForm.code.toUpperCase()} created and selected for the new session`)
      setCourseForm({ code: '', title: '', teacher: '' })
      setCourseOpen(false)
      setSessionForm((current) => ({ ...current, course_id: String(created.id) }))
      load()
    } catch (err) {
      push(err.message, 'error')
    } finally {
      setBusy('')
    }
  }

  async function addSession(event) {
    event.preventDefault()
    if (!sessionForm.course_id) {
      push('Create a course first', 'error')
      return
    }
    setBusy('session')
    try {
      await api.createSession({
        course_id: Number(sessionForm.course_id),
        date: sessionForm.date,
        start_time: sessionForm.start_time || null,
        room: sessionForm.room || null,
      })
      push('Session created')
      load()
    } catch (err) {
      push(err.message, 'error')
    } finally {
      setBusy('')
    }
  }

  async function clearMarks(session) {
    const confirmed = window.confirm(
      `Clear all ${session.marks} attendance entries in ${session.course_code} ${session.date}? The session and roster stay.`,
    )
    if (!confirmed) return
    try {
      const data = await api.clearSessionMarks(session.id)
      push(`${data.removed} entr${data.removed === 1 ? 'y' : 'ies'} cleared`)
      load()
    } catch (err) {
      push(err.message, 'error')
    }
  }

  async function removeSession(session) {
    const confirmed = window.confirm(
      `Delete the ${session.course_code} session on ${session.date} ${session.start_time ?? ''}? This also removes its ${session.marks} attendance entries. This cannot be undone.`,
    )
    if (!confirmed) return
    try {
      const data = await api.deleteSession(session.id)
      push(`Session deleted · ${data.marks_removed} entr${data.marks_removed === 1 ? 'y' : 'ies'} removed`)
      load()
    } catch (err) {
      push(err.message, 'error')
    }
  }

  if (loading) {
    return (
      <div className="card p-6">
        <Spinner label="Loading courses" />
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <section className="card">
        <div className="card-head">
          <div>
            <h2 className="card-title">Courses</h2>
            <p className="card-sub">Enroll students once; each course reuses the same templates</p>
          </div>
          <span className="badge-slate">{courses.length} total</span>
        </div>
        <table className="w-full border-collapse">
          <thead className="bg-canvas/60">
            <tr>
              <th className="th">Code</th>
              <th className="th">Title</th>
              <th className="th">Teacher</th>
              <th className="th">Students</th>
              <th className="th text-right">Sessions</th>
            </tr>
          </thead>
          <tbody>
            {courses.map((course) => (
              <tr key={course.id} className="border-t border-line">
                <td className="td font-medium">{course.code}</td>
                <td className="td">{course.title}</td>
                <td className="td text-xs text-muted">{course.teacher || '—'}</td>
                <td className="td">
                  <span className="badge-slate">{course.students}</span>
                </td>
                <td className="td text-right">
                  <span className="badge-slate">{course.sessions}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <div className="grid grid-cols-3 gap-6">
        <section className="card col-span-2">
          <div className="card-head">
            <div>
              <h2 className="card-title">Sessions</h2>
              <p className="card-sub">One row per class meeting</p>
            </div>
            <span className="badge-slate">{sessions.length} total</span>
          </div>
          {sessions.length === 0 ? (
            <Empty
              title="No sessions yet"
              hint="Create a course on the right, then add its first session."
              icon={CalendarPlus}
            />
          ) : (
            <table className="w-full border-collapse">
              <thead className="bg-canvas/60">
                <tr>
                  <th className="th">Course</th>
                  <th className="th">Date</th>
                  <th className="th">Start</th>
                  <th className="th">Room</th>
                  <th className="th">Marks</th>
                  <th className="th">Roster</th>
                  <th className="th text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {sessions.map((session) => (
                  <tr key={session.id} className="border-t border-line hover:bg-canvas/40">
                    <td className="td">
                      <span className="font-medium">{session.course_code}</span>
                      <span className="ml-2 text-xs text-muted">{session.course_title}</span>
                    </td>
                    <td className="td font-mono text-xs">{session.date}</td>
                    <td className="td text-xs text-muted">{session.start_time || '—'}</td>
                    <td className="td text-xs text-muted">{session.room || '—'}</td>
                    <td className="td">
                      <span className="badge-slate">{session.marks}</span>
                    </td>
                    <td className="td">
                      <span className="badge-slate">{session.roster}</span>
                    </td>
                    <td className="td">
                      <div className="flex items-center justify-end gap-1">
                        <Link
                          to={`/mark?session=${session.id}`}
                          className="inline-flex items-center gap-1 rounded px-1.5 py-1 text-xs font-medium text-brand-600 hover:bg-brand-50 hover:text-brand-700"
                        >
                          Mark <ArrowUpRight className="h-3 w-3" />
                        </Link>
                        <button
                          onClick={() => clearMarks(session)}
                          title="Clear attendance entries (keep session)"
                          className="flex h-7 w-7 items-center justify-center rounded text-slate-400 hover:bg-amber-50 hover:text-amber-700"
                        >
                          <Eraser className="h-3.5 w-3.5" />
                        </button>
                        <button
                          onClick={() => removeSession(session)}
                          title="Delete session and its entries"
                          className="flex h-7 w-7 items-center justify-center rounded text-slate-400 hover:bg-red-50 hover:text-red-600"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>

        <div className="space-y-5">
          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="card-title">New session</h2>
                <p className="card-sub">Date + time identify the register</p>
              </div>
              <button
                type="button"
                onClick={() => setCourseOpen((open) => !open)}
                className="btn-ghost btn-sm"
              >
                <Plus className="h-3.5 w-3.5" /> New course
              </button>
            </div>
            <form onSubmit={addSession} className="space-y-3 px-5 py-4">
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
                {courses.find((course) => String(course.id) === sessionForm.course_id)?.students ===
                0 ? (
                  <p className="mt-1 text-[11px] leading-snug text-amber-700">
                    This course has no roster yet. Add students on the Students page, or create the
                    session and use Manual mode.
                  </p>
                ) : null}
              </div>

              {courseOpen ? (
                <div className="space-y-2 rounded-lg border border-line bg-canvas/40 p-3">
                  <p className="text-[11px] font-medium uppercase tracking-wide text-muted">
                    Create a course
                  </p>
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
                  <input
                    value={courseForm.teacher}
                    onChange={(event) =>
                      setCourseForm({ ...courseForm, teacher: event.target.value })
                    }
                    placeholder="Instructor (optional)"
                    className="field text-xs"
                  />
                  <button
                    type="button"
                    onClick={addCourse}
                    disabled={busy === 'course'}
                    className="btn-ghost btn-sm w-full"
                  >
                    {busy === 'course' ? 'Creating…' : 'Add course and select it'}
                  </button>
                </div>
              ) : null}

              <div className="grid grid-cols-2 gap-3">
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
                  <label className="label">Start time</label>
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
                  onChange={(event) => setSessionForm({ ...sessionForm, room: event.target.value })}
                  placeholder="Lab 3"
                  className="field"
                />
              </div>
              <button disabled={busy === 'session'} className="btn-primary w-full">
                <Plus className="h-4 w-4" /> {busy === 'session' ? 'Creating…' : 'Add session'}
              </button>
            </form>
          </section>
        </div>
      </div>

      <SectionNote>
        Sessions with the same course, date and start time are treated as one register. Create a new
        session per class meeting — attendance is unique per student per session.
      </SectionNote>
    </div>
  )
}
