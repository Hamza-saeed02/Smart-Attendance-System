import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowUpRight,
  CalendarDays,
  CheckCircle2,
  ScanFace,
  Users,
  Layers,
  ShieldCheck,
} from 'lucide-react'
import { api } from '../api'
import { Empty, SectionNote, Spinner, Stat } from '../components/ui'

export default function Dashboard() {
  const [health, setHealth] = useState(null)
  const [sessions, setSessions] = useState([])
  const [attendance, setAttendance] = useState([])
  const [metrics, setMetrics] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    Promise.all([api.health(), api.sessions(), api.attendance(), api.metrics()])
      .then(([healthData, sessionData, attendanceData, metricsData]) => {
        if (!active) return
        setHealth(healthData)
        setSessions(sessionData)
        setAttendance(attendanceData)
        setMetrics(metricsData)
      })
      .catch((err) => active && setError(err.message))
      .finally(() => active && setLoading(false))
    return () => {
      active = false
    }
  }, [])

  const today = new Date().toISOString().slice(0, 10)
  const marksToday = attendance.filter((row) => row.session === today).length
  const pending = attendance.filter((row) => row.status === 'review').length

  if (loading) {
    return (
      <div className="card p-6">
        <Spinner label="Loading dashboard" />
      </div>
    )
  }

  if (error) {
    return (
      <div className="card p-6">
        <p className="text-sm font-medium text-red-600">Could not reach the API</p>
        <p className="mt-1 text-xs text-muted">{error}</p>
        <p className="mt-3 text-xs text-muted">
          Start the backend with <code className="font-mono">uvicorn server.app:app --port 8000</code>.
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-4 gap-4">
        <Stat
          label="Enrolled students"
          value={health?.students ?? 0}
          hint={`${health?.templates ?? 0} face templates`}
          icon={Users}
        />
        <Stat
          label="Marks recorded"
          value={attendance.length}
          hint={`${marksToday} today`}
          icon={CheckCircle2}
          tone="emerald"
        />
        <Stat
          label="Sessions"
          value={health?.sessions ?? 0}
          hint="Across all courses"
          icon={CalendarDays}
          tone="slate"
        />
        <Stat
          label="Awaiting review"
          value={pending}
          hint={pending ? 'Low-confidence matches' : 'Queue is clear'}
          icon={ShieldCheck}
          tone={pending ? 'amber' : 'emerald'}
        />
      </div>

      <div className="grid grid-cols-3 gap-6">
        <section className="card col-span-2">
          <div className="card-head">
            <div>
              <h2 className="card-title">Recent sessions</h2>
              <p className="card-sub">Latest registers first</p>
            </div>
            <Link to="/sessions" className="text-xs font-medium text-brand-600 hover:text-brand-700">
              Manage sessions
            </Link>
          </div>
          {sessions.length === 0 ? (
            <Empty
              title="No sessions yet"
              hint="Create a course session first, then upload a class photo."
            />
          ) : (
            <table className="w-full border-collapse">
              <thead className="bg-canvas/60">
                <tr>
                  <th className="th">Course</th>
                  <th className="th">Date</th>
                  <th className="th">Room</th>
                  <th className="th">Marks</th>
                  <th className="th text-right">Action</th>
                </tr>
              </thead>
              <tbody>
                {sessions.slice(0, 6).map((session) => (
                  <tr key={session.id} className="border-t border-line hover:bg-canvas/40">
                    <td className="td">
                      <span className="font-medium">{session.course_code}</span>
                      <span className="ml-2 text-xs text-muted">{session.course_title}</span>
                    </td>
                    <td className="td font-mono text-xs">{session.date}</td>
                    <td className="td text-muted">{session.room || '—'}</td>
                    <td className="td">
                      <span className="badge-slate">{session.marks}</span>
                    </td>
                    <td className="td text-right">
                      <Link
                        to={`/mark?session=${session.id}`}
                        className="inline-flex items-center gap-1 text-xs font-medium text-brand-600 hover:text-brand-700"
                      >
                        Mark <ArrowUpRight className="h-3 w-3" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>

        <div className="space-y-6">
          <section className="card p-5">
            <h2 className="card-title">Quick actions</h2>
            <div className="mt-4 space-y-2">
              <Link to="/mark" className="btn-primary w-full">
                <ScanFace className="h-4 w-4" /> Mark a class photo
              </Link>
              <Link to="/students" className="btn-ghost w-full">
                <Users className="h-4 w-4" /> Enroll a student
              </Link>
              <Link to="/results" className="btn-ghost w-full">
                <Layers className="h-4 w-4" /> View evaluation
              </Link>
            </div>
          </section>

          <section className="card p-5">
            <h2 className="card-title">Recognition stack</h2>
            <dl className="mt-3 space-y-2 text-xs">
              <div className="flex justify-between">
                <dt className="text-muted">Detector</dt>
                <dd className="font-medium">YuNet 2023mar</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-muted">Embedder</dt>
                <dd className="font-medium">SFace 128-d</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-muted">Accept threshold</dt>
                <dd className="font-mono">0.48</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-muted">Measured EER</dt>
                <dd className="font-mono">
                  {metrics?.eer !== null && metrics?.eer !== undefined
                    ? `${(metrics.eer * 100).toFixed(1)}%`
                    : '—'}
                </dd>
              </div>
            </dl>
            <p className="mt-4 text-[11px] leading-relaxed text-muted">
              Embeddings only are stored. Source photos never enter the database.
            </p>
          </section>
        </div>
      </div>

      <SectionNote>
        Metrics come from 15 test photos, 5 enrolled identities and 8 unknown faces. Treat the
        0% EER as an upper bound — accuracy drops as the population grows.
      </SectionNote>
    </div>
  )
}
