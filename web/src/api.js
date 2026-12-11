const BASE = import.meta.env.VITE_API ?? ''

async function request(path, options = {}) {
  const response = await fetch(BASE + path, options)
  const type = response.headers.get('content-type') || ''

  if (!response.ok) {
    let message = `Request failed (${response.status})`
    try {
      const body = await response.json()
      const detail = body.detail ?? body
      message =
        typeof detail === 'string'
          ? detail
          : detail?.message
            ? `${detail.message}${detail.rejected?.length ? `: ${detail.rejected.join(', ')}` : ''}`
            : JSON.stringify(detail)
    } catch {
      /* keep default message */
    }
    throw new Error(message)
  }

  return type.includes('application/json') ? response.json() : response.text()
}

export const api = {
  health: () => request('/api/health'),
  students: () => request('/api/students'),
  createStudent: (form) => request('/api/students', { method: 'POST', body: form }),
  deleteStudent: (id) => request(`/api/students/${id}`, { method: 'DELETE' }),
  courses: () => request('/api/courses'),
  createCourse: (payload) =>
    request('/api/courses', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  sessions: (courseId) =>
    request(`/api/sessions${courseId ? `?course_id=${courseId}` : ''}`),
  createSession: (payload) =>
    request('/api/sessions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  mark: (form) => request('/api/mark', { method: 'POST', body: form }),
  attendance: ({ sessionId, course } = {}) => {
    const params = new URLSearchParams()
    if (sessionId) params.set('session_id', sessionId)
    if (course) params.set('course', course)
    const query = params.toString()
    return request(`/api/attendance${query ? `?${query}` : ''}`)
  },
  patchAttendance: (id, status) =>
    request(`/api/attendance/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status }),
    }),
  manualMark: (payload) =>
    request('/api/attendance/manual', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  csvUrl: (sessionId) =>
    `${BASE}/api/attendance.csv${sessionId ? `?session_id=${sessionId}` : ''}`,
  metrics: () => request('/api/metrics'),
  figureUrl: (name) => `${BASE}/api/figures/${name}`,
  liveness: (form) => request('/api/liveness', { method: 'POST', body: form }),
}
