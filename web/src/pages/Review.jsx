import { useCallback, useEffect, useMemo, useState } from 'react'
import { Check, ClipboardCheck, UserPlus, X } from 'lucide-react'
import { api } from '../api'
import { useToast } from '../components/Toast'
import { Confidence, Empty, Spinner, StatusBadge } from '../components/ui'

const sessionLabel = (session) =>
  `${session.course_code} · ${session.date}${
    session.start_time ? ` ${session.start_time.slice(0, 5)}` : ''
  }`

export default function Review() {
  const { push } = useToast()
  const [rows, setRows] = useState([])
  const [sessions, setSessions] = useState([])
  const [roster, setRoster] = useState(null)
  const [filter, setFilter] = useState('review')
  const [sessionFilter, setSessionFilter] = useState('')
  const [loading, setLoading] = useState(true)
  const [manual, setManual] = useState({ session_id: '', student_id: '' })
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    setLoading(true)
    Promise.all([api.attendance(), api.sessions()])
      .then(([attendance, sessionData]) => {
        setRows(attendance)
        setSessions(sessionData)
        setManual((current) => ({
          ...current,
          session_id: current.session_id || (sessionData[0] ? String(sessionData[0].id) : ''),
        }))
      })
      .catch((err) => push(err.message, 'error'))
      .finally(() => setLoading(false))
  }, [push])

  useEffect(() => {
    load()
  }, [load])

  useEffect(() => {
    if (!manual.session_id) {
      setRoster(null)
      return
    }
    let active = true
    api
      .roster(manual.session_id)
      .then((data) => {
        if (!active) return
        setRoster(data)
        setManual((current) => ({
          ...current,
          student_id:
            data.roster.some(
              (student) => String(student.id) === current.student_id && !student.mark_id,
            )
              ? current.student_id
              : data.roster.find((student) => !student.mark_id)
                ? String(data.roster.find((student) => !student.mark_id).id)
                : '',
        }))
      })
      .catch((err) => {
        if (active) {
          setRoster(null)
          push(err.message, 'error')
        }
      })
    return () => {
      active = false
    }
  }, [manual.session_id, push])

  const manualStudents = roster?.roster ?? []
  const unmarkedStudents = manualStudents.filter((student) => !student.mark_id)

  const visible = useMemo(
    () =>
      rows.filter(
        (row) =>
          (filter === 'all' || row.status === filter) &&
          (!sessionFilter || String(row.session_id) === sessionFilter),
      ),
    [rows, filter, sessionFilter],
  )

  const counts = useMemo(
    () => ({
      review: rows.filter((row) => row.status === 'review').length,
      ok: rows.filter((row) => row.status === 'ok').length,
      manual: rows.filter((row) => row.status === 'manual').length,
      absent: rows.filter((row) => row.status === 'absent').length,
    }),
    [rows],
  )

  async function decide(row, status) {
    try {
      await api.patchAttendance(row.id, status)
      push(
        status === 'ok'
          ? `${row.student} confirmed present`
          : `${row.student} marked absent`,
      )
      load()
    } catch (err) {
      push(err.message, 'error')
    }
  }

  async function addManual() {
    if (!manual.session_id || !manual.student_id) {
      push('Pick a session and a student', 'error')
      return
    }
    setBusy(true)
    try {
      const created = await api.manualMark({
        session_id: Number(manual.session_id),
        student_id: Number(manual.student_id),
      })
      push(`${created.student} marked present manually`)
      load()
    } catch (err) {
      push(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-4 gap-4">
        {[
          ['Needs review', counts.review, 'text-amber-600'],
          ['Present', counts.ok, 'text-emerald-600'],
          ['Manual entries', counts.manual, 'text-slate-700'],
          ['Marked absent', counts.absent, 'text-red-600'],
        ].map(([label, value, tone]) => (
          <div key={label} className="card p-4">
            <p className="text-xs text-muted">{label}</p>
            <p className={`mt-1 text-2xl font-semibold ${tone}`}>{value}</p>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-3 gap-6">
        <section className="card col-span-2">
          <div className="card-head">
            <div>
              <h2 className="card-title">Register entries</h2>
              <p className="card-sub">Low-confidence matches wait here for a teacher decision</p>
            </div>
            <div className="flex items-center gap-2">
              <select
                value={sessionFilter}
                onChange={(event) => setSessionFilter(event.target.value)}
                className="field w-44 py-1.5 text-xs"
              >
                <option value="">All sessions</option>
                {sessions.map((session) => (
                  <option key={session.id} value={session.id}>
                    {sessionLabel(session)}
                  </option>
                ))}
              </select>
              <select
                value={filter}
                onChange={(event) => setFilter(event.target.value)}
                className="field w-36 py-1.5 text-xs"
              >
                <option value="review">Needs review</option>
                <option value="all">All statuses</option>
                <option value="ok">Present</option>
                <option value="manual">Manual</option>
                <option value="absent">Absent</option>
              </select>
            </div>
          </div>

          {loading ? (
            <div className="px-5 py-6">
              <Spinner label="Loading register" />
            </div>
          ) : visible.length === 0 ? (
            <Empty
              title={filter === 'review' ? 'Review queue is clear' : 'No entries match this filter'}
              hint="Matches between 0.48 and 0.55 are flagged here automatically."
              icon={ClipboardCheck}
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse">
                <thead className="bg-canvas/60">
                  <tr>
                    <th className="th">Student</th>
                    <th className="th">Course</th>
                    <th className="th">Session</th>
                    <th className="th">Confidence</th>
                    <th className="th">Status</th>
                    <th className="th text-right">Decision</th>
                  </tr>
                </thead>
                <tbody>
                  {visible.map((row) => (
                    <tr key={row.id} className="border-t border-line hover:bg-canvas/40">
                      <td className="td capitalize">{row.student}</td>
                      <td className="td">{row.course}</td>
                      <td className="td font-mono text-xs">{row.session}</td>
                      <td className="td">
                        <Confidence value={row.confidence} />
                      </td>
                      <td className="td">
                        <StatusBadge status={row.status} />
                      </td>
                      <td className="td text-right">
                        <div className="flex justify-end gap-1.5">
                          <button
                            onClick={() => decide(row, 'ok')}
                            disabled={row.status === 'ok'}
                            className="btn-ghost btn-sm text-emerald-700"
                            title="Confirm present"
                          >
                            <Check className="h-3.5 w-3.5" /> Accept
                          </button>
                          <button
                            onClick={() => decide(row, 'absent')}
                            disabled={row.status === 'absent'}
                            className="btn-ghost btn-sm text-red-700"
                            title="Mark absent"
                          >
                            <X className="h-3.5 w-3.5" /> Reject
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="card h-fit">
          <div className="card-head">
            <div>
              <h2 className="card-title">Manual entry</h2>
              <p className="card-sub">For students whose face was not recognised</p>
            </div>
          </div>
          <div className="space-y-3 px-5 py-4">
            <div>
              <label className="label">Session</label>
              <select
                value={manual.session_id}
                onChange={(event) => setManual({ ...manual, session_id: event.target.value })}
                className="field"
              >
                <option value="">Select session</option>
                {sessions.map((session) => (
                  <option key={session.id} value={session.id}>
                    {sessionLabel(session)}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="label">Student</label>
              <select
                value={manual.student_id}
                onChange={(event) => setManual({ ...manual, student_id: event.target.value })}
                className="field"
                disabled={!manualStudents.length}
              >
                <option value="">
                  {unmarkedStudents.length ? 'Select student' : 'Everyone is already marked'}
                </option>
                {manualStudents.map((student) => (
                  <option key={student.id} value={student.id} disabled={Boolean(student.mark_id)}>
                    {student.name}
                    {student.mark_id ? ' · already marked' : ''}
                  </option>
                ))}
              </select>
              <p className="mt-1 text-[11px] text-muted">
                Only students on {roster?.course_code ?? 'this course'}&apos;s roster are listed.
              </p>
              {roster && manualStudents.length > 0 && unmarkedStudents.length === 0 ? (
                <p className="mt-1 text-[11px] text-amber-700">
                  Everyone on this roster is already marked for this session. Change a mark in
                  Mark attendance.
                </p>
              ) : null}
            </div>
            <button
              onClick={addManual}
              disabled={busy || !manual.student_id}
              className="btn-primary w-full"
            >
              <UserPlus className="h-4 w-4" /> {busy ? 'Saving…' : 'Mark present'}
            </button>
            <p className="text-[11px] leading-relaxed text-muted">
              Manual marks are stored with status <code className="font-mono">manual</code> and an
              audit-log entry naming the teacher action.
            </p>
          </div>
        </section>
      </div>
    </div>
  )
}
