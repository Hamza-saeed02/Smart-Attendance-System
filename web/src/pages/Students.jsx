import { useCallback, useEffect, useRef, useState } from 'react'
import { ImagePlus, Trash2, UserPlus, Users, X } from 'lucide-react'
import { api } from '../api'
import { useToast } from '../components/Toast'
import { Empty, Modal, Spinner } from '../components/ui'

const splitCodes = (value) => (value ? value.split(',') : [])
const splitIds = (value) => (value ? value.split(',').map(Number) : [])

export default function Students() {
  const { push } = useToast()
  const inputRef = useRef(null)
  const [courses, setCourses] = useState([])
  const [students, setStudents] = useState([])
  const [courseFilter, setCourseFilter] = useState('')
  const [loading, setLoading] = useState(true)
  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')
  const [courseId, setCourseId] = useState('')
  const [files, setFiles] = useState([])
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    setLoading(true)
    Promise.all([api.students(), api.courses()])
      .then(([studentData, courseData]) => {
        setStudents(studentData)
        setCourses(courseData)
        setCourseId((current) => current || (courseData[0] ? String(courseData[0].id) : ''))
      })
      .catch((err) => push(err.message, 'error'))
      .finally(() => setLoading(false))
  }, [push])

  useEffect(() => {
    load()
  }, [load])

  function reset() {
    setOpen(false)
    setName('')
    setFiles([])
    setCourseId(courseFilter || (courses[0] ? String(courses[0].id) : ''))
  }

  function openEnroll() {
    setCourseId(courseFilter || (courses[0] ? String(courses[0].id) : ''))
    setOpen(true)
  }

  async function submit(event) {
    event.preventDefault()
    if (!name.trim()) {
      push('Enter the student name', 'error')
      return
    }
    if (!courseId) {
      push('Pick the course this student belongs to', 'error')
      return
    }
    setBusy(true)
    const form = new FormData()
    form.append('name', name.trim())
    form.append('course_id', courseId)
    files.forEach((file) => form.append('files', file))
    try {
      const created = await api.createStudent(form)
      push(
        files.length
          ? `${created.name} added to the course with ${created.templates} template(s)`
          : `${created.name} added for manual attendance (no photos)`,
      )
      if (created.rejected?.length) {
        push(`Rejected: ${created.rejected.join(', ')}`, 'error')
      }
      reset()
      load()
    } catch (err) {
      push(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  async function remove(student) {
    const confirmed = window.confirm(
      `Delete ${student.name}? This removes all ${student.templates} face template(s) and their course memberships. Attendance history is kept but anonymised.`,
    )
    if (!confirmed) return
    try {
      const result = await api.deleteStudent(student.id)
      push(`${student.name} deleted · ${result.templates_removed} template(s) removed`)
      load()
    } catch (err) {
      push(err.message, 'error')
    }
  }

  async function addToCourse(student, nextCourseId) {
    if (!nextCourseId) return
    try {
      await api.addToCourse(Number(nextCourseId), student.id)
      const course = courses.find((entry) => String(entry.id) === nextCourseId)
      push(`${student.name} added to ${course?.code ?? 'the course'}`)
      load()
    } catch (err) {
      push(err.message, 'error')
    }
  }

  const visible = students.filter((student) =>
    courseFilter ? splitIds(student.course_ids).includes(Number(courseFilter)) : true,
  )
  const courseFilterLabel = courses.find((course) => String(course.id) === courseFilter)

  return (
    <div className="space-y-6">
      <div className="card">
        <div className="card-head">
          <div>
            <h2 className="card-title">Enrollment register</h2>
            <p className="card-sub">
              Recognition is scoped to a course roster — a student is only matched in the courses
              they belong to
            </p>
          </div>
          <div className="flex items-center gap-2">
            <select
              value={courseFilter}
              onChange={(event) => setCourseFilter(event.target.value)}
              className="field w-44 py-1.5 text-xs"
            >
              <option value="">All courses</option>
              {courses.map((course) => (
                <option key={course.id} value={course.id}>
                  {course.code} — {course.title}
                </option>
              ))}
            </select>
            <button onClick={openEnroll} className="btn-primary">
              <UserPlus className="h-4 w-4" /> Enroll student
            </button>
          </div>
        </div>

        {loading ? (
          <div className="px-5 py-6">
            <Spinner label="Loading students" />
          </div>
        ) : visible.length === 0 ? (
          <Empty
            title={courseFilter ? `No students in ${courseFilterLabel?.code ?? 'this course'}` : 'No students enrolled'}
            hint="Add a student to this course — photos are optional for manual attendance."
            icon={Users}
          />
        ) : (
          <table className="w-full border-collapse">
            <thead className="bg-canvas/60">
              <tr>
                <th className="th">Student</th>
                <th className="th">Courses</th>
                <th className="th">Templates</th>
                <th className="th">Enrolled at</th>
                <th className="th text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {visible.map((student) => {
                const codes = splitCodes(student.course_codes)
                const ids = splitIds(student.course_ids)
                const missing = courses.filter((course) => !ids.includes(course.id))
                return (
                  <tr key={student.id} className="border-t border-line hover:bg-canvas/40">
                    <td className="td">
                      <div className="flex items-center gap-2.5">
                        <div className="flex h-8 w-8 items-center justify-center rounded-full bg-brand-50 text-xs font-semibold uppercase text-brand-600">
                          {student.name.slice(0, 2)}
                        </div>
                        <span className="capitalize">{student.name}</span>
                      </div>
                    </td>
                    <td className="td">
                      {codes.length ? (
                        <div className="flex flex-wrap gap-1">
                          {codes.map((code) => (
                            <span key={code} className="badge-slate">
                              {code}
                            </span>
                          ))}
                        </div>
                      ) : (
                        <span className="text-[11px] text-muted">no course</span>
                      )}
                    </td>
                    <td className="td">
                      {student.templates ? (
                        <span className="badge-slate">{student.templates}</span>
                      ) : (
                        <span className="badge-amber">manual only</span>
                      )}
                    </td>
                    <td className="td text-xs text-muted">
                      {student.created_at ? student.created_at.slice(0, 10) : 'legacy record'}
                    </td>
                    <td className="td">
                      <div className="flex items-center justify-end gap-2">
                        {missing.length ? (
                          <select
                            value=""
                            onChange={(event) => addToCourse(student, event.target.value)}
                            className="field w-32 py-1 text-[11px]"
                            aria-label={`Add ${student.name} to another course`}
                          >
                            <option value="">Add to course…</option>
                            {missing.map((course) => (
                              <option key={course.id} value={course.id}>
                                {course.code}
                              </option>
                            ))}
                          </select>
                        ) : null}
                        <button onClick={() => remove(student)} className="btn-danger btn-sm">
                          <Trash2 className="h-3.5 w-3.5" /> Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        )}
      </div>

      <div className="card p-5">
        <h2 className="card-title">Enrollment guidance</h2>
        <ul className="mt-3 space-y-1.5 text-[12px] leading-relaxed text-slate-600">
          <li>• Enrollment is per course; a student only matches faces in courses they belong to.</li>
          <li>• Use 3–15 photos per student, taken on different days if possible.</li>
          <li>• Photos are optional: no photos means manual attendance only in that class.</li>
          <li>• Faces should be at least 60 px wide, front-facing, no heavy occlusion.</li>
          <li>• Do not reuse test photos for enrollment — it inflates recognition accuracy.</li>
          <li>• Deleting a student removes templates and course links; attendance rows stay for audit.</li>
        </ul>
      </div>

      {open ? (
        <Modal
          title="Enroll a student"
          subtitle="Photos are processed locally and discarded after embedding"
          onClose={reset}
          footer={
            <div className="flex justify-end gap-2">
              <button onClick={reset} className="btn-ghost">
                Cancel
              </button>
              <button onClick={submit} disabled={busy} className="btn-primary">
                {busy ? 'Processing…' : 'Add student'}
              </button>
            </div>
          }
        >
          <form onSubmit={submit} className="space-y-4">
            <div>
              <label className="label">Student name</label>
              <input
                value={name}
                onChange={(event) => setName(event.target.value)}
                placeholder="e.g. ali_hassan"
                className="field"
                autoFocus
              />
              <p className="mt-1 text-[11px] text-muted">
                Lowercase, no spaces — this becomes the student id in the register.
              </p>
            </div>

            <div>
              <label className="label">Course</label>
              <select
                value={courseId}
                onChange={(event) => setCourseId(event.target.value)}
                className="field"
              >
                <option value="">Select course</option>
                {courses.map((course) => (
                  <option key={course.id} value={course.id}>
                    {course.code} — {course.title}
                  </option>
                ))}
              </select>
              <p className="mt-1 text-[11px] text-muted">
                The student is recognised and marked only in this course.
              </p>
            </div>

            <div>
              <label className="label">Face photos (optional)</label>
              <button
                type="button"
                onClick={() => inputRef.current?.click()}
                className="flex w-full flex-col items-center justify-center gap-1.5 rounded-lg border-2 border-dashed border-line bg-canvas/50 px-3 py-6 text-center hover:bg-canvas"
              >
                <ImagePlus className="h-4 w-4 text-brand-500" />
                <span className="text-[12px] font-medium">
                  {files.length ? `${files.length} photo(s) selected` : 'Choose photos (or skip)'}
                </span>
                <span className="text-[11px] text-muted">
                  No photos → manual attendance only
                </span>
              </button>
              <input
                ref={inputRef}
                type="file"
                accept="image/*"
                multiple
                className="hidden"
                onChange={(event) => {
                  const picked = Array.from(event.target.files || [])
                  const seen = new Set(files.map((file) => `${file.name}:${file.size}:${file.lastModified}`))
                  const fresh = picked.filter(
                    (file) => !seen.has(`${file.name}:${file.size}:${file.lastModified}`),
                  )
                  if (fresh.length) setFiles([...files, ...fresh])
                  event.target.value = ''
                }}
              />
              {files.length ? (
                <ul className="mt-2 max-h-32 space-y-1 overflow-y-auto scrollbar-thin">
                  {files.map((file, index) => (
                    <li
                      key={`${file.name}-${index}`}
                      className="flex items-center gap-2 rounded border border-line bg-white px-2 py-1 text-[11px]"
                    >
                      <span className="min-w-0 flex-1 truncate text-slate-600">
                        {file.name} · {(file.size / 1024).toFixed(0)} KB
                      </span>
                      <button
                        type="button"
                        onClick={() => setFiles(files.filter((_, position) => position !== index))}
                        className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-slate-400 hover:bg-red-50 hover:text-red-600"
                        aria-label={`Remove ${file.name}`}
                        title="Remove photo"
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          </form>
        </Modal>
      ) : null}
    </div>
  )
}
