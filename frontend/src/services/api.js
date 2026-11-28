import axios from 'axios';

const rawBaseURL = import.meta.env.VITE_API_BASE_URL || (import.meta.env.PROD ? '' : 'http://localhost:8000');
const api = axios.create({
  baseURL: rawBaseURL.endsWith('/api/v1') ? rawBaseURL : `${rawBaseURL.replace(/\/$/, '')}/api/v1`,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Interceptor to inject JWT token in outgoing requests
api.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Auth endpoints
export const authApi = {
  getCaptcha: async () => {
    const response = await api.get('/auth/captcha');
    return response.data;
  },
  login: async ({ email, password, captcha_id, captcha_code }) => {
    // Enterprise JSON login with server-side CAPTCHA verification
    const response = await api.post('/auth/login', {
      email,
      password,
      captcha_id,
      captcha_code,
    });
    return response.data;
  },
  verifyMfa: async ({ mfa_token, code }) => {
    const response = await api.post('/auth/mfa/verify', { mfa_token, code });
    return response.data;
  },
  setupMfa: async () => {
    const response = await api.post('/auth/mfa/setup');
    return response.data;
  },
  enableMfa: async (code) => {
    const response = await api.post('/auth/mfa/enable', { code });
    return response.data;
  },
  disableMfa: async (password) => {
    const response = await api.post('/auth/mfa/disable', { password });
    return response.data;
  },
  forgotPassword: async (email) => {
    const response = await api.post('/auth/forgot-password', { email });
    return response.data;
  },
  resetPassword: async ({ token, new_password }) => {
    const response = await api.post('/auth/reset-password', { token, new_password });
    return response.data;
  },
  register: async (email, password, role = 'Student') => {
    const response = await api.post('/auth/register', { email, password, role });
    return response.data;
  },
  getProfile: async () => {
    const response = await api.get('/auth/me');
    return response.data;
  },
  getSecurityEvents: async () => {
    const response = await api.get('/auth/admin/security/events');
    return response.data;
  },
  acknowledgeSecurityEvent: async (id) => {
    const response = await api.post(`/auth/admin/security/events/${id}/acknowledge`);
    return response.data;
  },
  getSocMetrics: async () => {
    const response = await api.get('/auth/admin/security/soc-metrics');
    return response.data;
  },
  blockIp: async (data) => {
    const response = await api.post('/auth/admin/security/block-ip', data);
    return response.data;
  },
  unblockIp: async (ip) => {
    const response = await api.post('/auth/admin/security/unblock-ip', { ip });
    return response.data;
  },
  getBlockedIps: async () => {
    const response = await api.get('/auth/admin/security/blocked-ips');
    return response.data;
  },
  killAllSessions: async () => {
    const response = await api.post('/auth/admin/security/kill-sessions');
    return response.data;
  },
  getPasskeyChallenge: async (email) => {
    const response = await api.post('/auth/passkey/login-challenge', null, { params: { email } });
    return response.data;
  },
  verifyPasskey: async (data) => {
    const response = await api.post('/auth/passkey/login-verify', data);
    return response.data;
  },
  downloadAuditCsv: async () => {
    const response = await api.get('/auth/admin/security/export-audit', { responseType: 'blob' });
    const url = window.URL.createObjectURL(new Blob([response.data]));
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', `SRM_Security_Audit_${new Date().toISOString().slice(0,10)}.csv`);
    document.body.appendChild(link);
    link.click();
    link.remove();
  },
  enrollFaceLock: async (image) => {
    const response = await api.post('/auth/face-lock/enroll', { image });
    return response.data;
  },
  getFaceLockStatus: async (email = 'admin@college.edu') => {
    const response = await api.get('/auth/face-lock/status', { params: { email } });
    return response.data;
  },
  verifyFaceLockLogin: async (data) => {
    const response = await api.post('/auth/face-lock/verify-login', data);
    return response.data;
  },
  getDevLastOtp: async () => {
    const response = await api.get('/auth/dev/last-otp');
    return response.data;
  }
};

// Admin CRUD endpoints
export const adminApi = {
  getTimeSlots: () => api.get('/admin/timeslots').then(res => res.data),
  getDepartments: () => api.get('/admin/departments').then(res => res.data),
  createDepartment: (name) => api.post('/admin/departments', { name }).then(res => res.data),
  
  getSubjects: () => api.get('/admin/subjects').then(res => res.data),
  createSubject: (data) => api.post('/admin/subjects', data).then(res => res.data),
  updateSubject: (id, data) => api.put(`/admin/subjects/${id}`, data).then(res => res.data),
  deleteSubject: (id) => api.delete(`/admin/subjects/${id}`).then(res => res.data),
  
  getClassrooms: () => api.get('/admin/classrooms').then(res => res.data),
  createClassroom: (data) => api.post('/admin/classrooms', data).then(res => res.data),
  updateClassroom: (id, data) => api.put(`/admin/classrooms/${id}`, data).then(res => res.data),
  deleteClassroom: (id) => api.delete(`/admin/classrooms/${id}`).then(res => res.data),
  
  getSections: () => api.get('/admin/sections').then(res => res.data),
  createSection: (data) => api.post('/admin/sections', data).then(res => res.data),
  updateSection: (id, data) => api.put(`/admin/sections/${id}`, data).then(res => res.data),
  deleteSection: (id) => api.delete(`/admin/sections/${id}`).then(res => res.data),
  
  getStaff: () => api.get('/admin/staff').then(res => res.data),
  createStaff: (data) => api.post('/admin/staff', data).then(res => res.data),
  updateStaff: (id, data) => api.put(`/admin/staff/${id}`, data).then(res => res.data),
  deleteStaff: (id) => api.delete(`/admin/staff/${id}`).then(res => res.data),
  
  getStudents: () => api.get('/admin/students').then(res => res.data),
  createStudent: (data) => api.post('/admin/students', data).then(res => res.data),

  getSectionSubjects: () => api.get('/admin/section-subjects').then(res => res.data),
  createSectionSubject: (data) => api.post('/admin/section-subjects', data).then(res => res.data),
  updateSectionSubject: (id, data) => api.put(`/admin/section-subjects/${id}`, data).then(res => res.data),
  deleteSectionSubject: (id) => api.delete(`/admin/section-subjects/${id}`).then(res => res.data),

  importData: (type, file) => {
    const formData = new FormData();
    formData.append('file', file);
    return api.post(`/admin/import?type=${type}`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' }
    }).then(res => res.data);
  },

  importMaster: (file) => {
    const formData = new FormData();
    formData.append('file', file);
    return api.post('/admin/import-master', formData, {
      headers: { 'Content-Type': 'multipart/form-data' }
    }).then(res => res.data);
  },

  downloadTemplate: () => {
    return api.get('/admin/download-template', { responseType: 'blob' }).then(res => res.data);
  },

  downloadDepartmentTemplate: (departmentId) => {
    return api.get(`/admin/download-department-template/${departmentId}`, { responseType: 'blob' }).then(res => res.data);
  },

  uploadDepartmentExcel: (file, departmentId, autoGenerate = true) => {
    const formData = new FormData();
    formData.append('file', file);
    if (departmentId) formData.append('department_id', departmentId);
    formData.append('upload_mode', 'merge');
    formData.append('auto_generate', auto_generate);
    return api.post('/admin/upload-department-excel', formData, {
      headers: { 'Content-Type': 'multipart/form-data' }
    }).then(res => res.data);
  },

  getStats: () => api.get('/admin/stats').then(res => res.data),

  wipeAll: () => api.post('/admin/wipe-all').then(res => res.data)
};

// Hierarchy endpoints
export const hierarchyApi = {
  getTree: () => api.get('/hierarchy/tree').then(res => res.data),
  getSummary: () => api.get('/hierarchy/summary').then(res => res.data),
  getFaculties: () => api.get('/hierarchy/faculties').then(res => res.data),
  getDepartments: (facultyId) => api.get('/hierarchy/departments', { params: { faculty_id: facultyId } }).then(res => res.data),
  getPrograms: (deptId) => api.get('/hierarchy/programs', { params: { department_id: deptId } }).then(res => res.data),
  getSections: (filters = {}) => api.get('/hierarchy/sections', { params: filters }).then(res => res.data),
};

// Timetable endpoints
export const timetableApi = {
  getPublicStaff: () => api.get('/timetables/public/staff').then(res => res.data),
  getPublicSections: () => api.get('/timetables/public/sections').then(res => res.data),
  generate: (academicYear, semester, options = {}) => 
    api.post('/timetables/generate', { 
      academic_year: academicYear, 
      semester,
      scope: options.scope || 'ALL',
      department_id: options.department_id || null,
      program_id: options.program_id || null,
      section_id: options.section_id || null
    }).then(res => res.data),
  getSectionTimetable: (sectionId, date = '') => api.get(`/timetables/section/${sectionId}${date ? `?date=${date}` : ''}`).then(res => res.data),
  getStaffTimetable: (staffId) => api.get(`/timetables/staff/${staffId}`).then(res => res.data),
  validateOverride: (timetableId, details) => api.post('/timetables/validate-override', { timetable_id: timetableId, details }).then(res => res.data),
  saveOverride: (timetableId, details) => api.put('/timetables/save-override', { timetable_id: timetableId, details }).then(res => res.data),
  wipe: () => api.post('/timetables/wipe').then(res => res.data),
  getLiveStatus: (date, time) => api.get(`/timetables/live-status?date=${date}&time=${time}`).then(res => res.data),
  getTeacherScheduleForAbsence: (staffId, date) => api.get(`/timetables/absence/schedule?staff_id=${staffId}&date=${date}`).then(res => res.data),
  createSubstitution: (data) => api.post('/timetables/substitution', data).then(res => res.data),
  deleteSubstitution: (subId) => api.delete(`/timetables/substitution/${subId}`).then(res => res.data),
  getSubstitutionsByDate: (date) => api.get(`/timetables/substitutions/date/${date}`).then(res => res.data),
  getStaffLoadAnalytics: () => api.get('/timetables/analytics/staff-load').then(res => res.data),
  
  getPreAllocatedSlots: (sectionId = null) => api.get(`/timetables/pre-allocated-slots${sectionId ? `?section_id=${sectionId}` : ''}`).then(res => res.data),
  createPreAllocatedSlot: (data) => api.post('/timetables/pre-allocated-slots', data).then(res => res.data),
  deletePreAllocatedSlot: (slotId) => api.delete(`/timetables/pre-allocated-slots/${slotId}`).then(res => res.data),
  clearAllPreAllocatedSlots: () => api.delete('/timetables/pre-allocated-slots-clear-all').then(res => res.data),
  publishTimetables: (isPublished, semester = null) => api.post('/timetables/publish', { is_published: isPublished, semester }).then(res => res.data),
  getPublishStatus: () => api.get('/timetables/publish-status').then(res => res.data),

  auditConflicts: () => api.get('/timetables/audit-conflicts').then(res => res.data),
  getClassroomUtilization: () => api.get('/timetables/classrooms/utilization').then(res => res.data),
  getSubjectProgress: () => api.get('/timetables/subjects/progress').then(res => res.data),
  submitAutoLeaveRequest: (staffId, date, reason) => api.post('/timetables/substitutions/auto-leave', { staff_id: staffId, date, reason }).then(res => res.data),

  getMasterMatrix: () => api.get('/timetables/master-matrix').then(res => res.data),
  generateExamSchedule: (payload) => api.post('/timetables/generate-exam-schedule', payload).then(res => res.data),
  getExamSchedules: () => api.get('/timetables/exam-schedules').then(res => res.data),
  createBroadcast: (payload) => api.post('/timetables/broadcasts', payload).then(res => res.data),
  getBroadcasts: () => api.get('/timetables/broadcasts').then(res => res.data),
  updateSolverSettings: (payload) => api.post('/timetables/solver-settings', payload).then(res => res.data),
  getSolverSettings: () => api.get('/timetables/solver-settings').then(res => res.data),

  getICalUrl: (role, targetId) => `${api.defaults.baseURL || '/api/v1'}/timetables/export/ical/${role}/${targetId}`,
  saveStaffPreferences: (payload) => api.post('/timetables/staff-preferences', payload).then(res => res.data),
  getStaffPreferences: (staffId) => api.get(`/timetables/staff-preferences/${staffId}`).then(res => res.data),
  getClassroomEquipmentAudit: () => api.get('/timetables/classrooms/equipment-audit').then(res => res.data),
  getOpenElectivePool: () => api.get('/timetables/electives/pool').then(res => res.data),
  aiAutoSubstitute: (staffId, date, autoApply = false) => api.post('/timetables/absence/ai-auto-substitute', { staff_id: staffId, date, auto_apply: autoApply }).then(res => res.data),
  getLiveCampusOccupancy: () => api.get('/timetables/occupancy/live').then(res => res.data),
};

export const calendarApi = {
  getEvents: () => api.get('/admin/calendar-events').then(res => res.data),
  createEvent: (eventData) => api.post('/admin/calendar-events', eventData).then(res => res.data),
  deleteEvent: (eventId) => api.delete(`/admin/calendar-events/${eventId}`).then(res => res.data),
  clearEvents: () => api.delete('/admin/calendar-events-clear').then(res => res.data),
};

// Timetable Versioning, Repair & Explainable Diagnostics
export const versionApi = {
  explainConflicts: (academicYear = '2026-27', semester = 1) =>
    api.get(`/timetables/diagnostics/explain?academic_year=${academicYear}&semester=${semester}`).then(res => res.data),
  repairTimetable: (payload) =>
    api.post('/timetables/repair', payload).then(res => res.data),
  createVersion: (payload) =>
    api.post('/timetables/versions/create', payload).then(res => res.data),
  listVersions: (timetableId) =>
    api.get(`/timetables/versions?timetable_id=${timetableId}`).then(res => res.data),
  getVersion: (versionId) =>
    api.get(`/timetables/versions/${versionId}`).then(res => res.data),
  approveVersion: (versionId, notes = '') =>
    api.post(`/timetables/versions/${versionId}/approve`, { notes }).then(res => res.data),
  publishVersion: (versionId, notes = '') =>
    api.post(`/timetables/versions/${versionId}/publish`, { notes }).then(res => res.data),
  rollbackVersion: (versionId, notes = '') =>
    api.post(`/timetables/versions/${versionId}/rollback`, { notes }).then(res => res.data),
  compareVersions: (versionA, versionB) =>
    api.get(`/timetables/versions/compare/${versionA}/${versionB}`).then(res => res.data),
};

// Student & Faculty Attendance Management
export const attendanceApi = {
  createSession: (payload) =>
    api.post('/attendance/sessions', payload).then(res => res.data),
  getSessions: (params = {}) =>
    api.get('/attendance/sessions', { params }).then(res => res.data),
  markBulk: (payload) =>
    api.post('/attendance/mark-bulk', payload).then(res => res.data),
  getStudentSummary: (studentId) =>
    api.get(`/attendance/student/${studentId}/summary`).then(res => res.data),
  getSectionReport: (sectionId, date = '') =>
    api.get(`/attendance/section/${sectionId}/report${date ? `?date=${date}` : ''}`).then(res => res.data),
  submitCorrection: (payload) =>
    api.post('/attendance/corrections', payload).then(res => res.data),
  reviewCorrection: (correctionId, payload) =>
    api.post(`/attendance/corrections/${correctionId}/review`, payload).then(res => res.data),
  getShortages: (threshold = 75.0) =>
    api.get(`/attendance/shortages?threshold=${threshold}`).then(res => res.data),
};

// Faculty Leave & Absence Coverage Workflow
export const leaveApi = {
  applyLeave: (payload) =>
    api.post('/leave/apply', payload).then(res => res.data),
  getMyLeaves: () =>
    api.get('/leave/my-leaves').then(res => res.data),
  getAllLeaves: (status = '') =>
    api.get(`/leave/all${status ? `?status_filter=${status}` : ''}`).then(res => res.data),
  reviewLeave: (leaveId, payload) =>
    api.post(`/leave/${leaveId}/review`, payload).then(res => res.data),
  getAffectedClasses: (staffId, date) =>
    api.get(`/leave/affected-classes?staff_id=${staffId}&date=${date}`).then(res => res.data),
};

// Classroom & Lab Reservations
export const reservationsApi = {
  getReservations: (params = {}) =>
    api.get('/reservations', { params }).then(res => res.data),
  createReservation: (payload) =>
    api.post('/reservations', payload).then(res => res.data),
  cancelReservation: (id) =>
    api.delete(`/reservations/${id}`).then(res => res.data),
};

// Examination Management & Seating Allocation
export const examinationApi = {
  createSession: (payload) =>
    api.post('/examinations/sessions', payload).then(res => res.data),
  getSessions: () =>
    api.get('/examinations/sessions').then(res => res.data),
  generateSchedule: (sessionId) =>
    api.post(`/examinations/sessions/${sessionId}/generate-schedule`).then(res => res.data),
  getStudentSchedule: (registrationNumber) =>
    api.get(`/examinations/student/${registrationNumber}/schedule`).then(res => res.data),
  getHallChart: (sessionId, roomId) =>
    api.get(`/examinations/sessions/${sessionId}/hall-chart?room_id=${roomId}`).then(res => res.data),
  assignInvigilator: (payload) =>
    api.post('/examinations/invigilators/assign', payload).then(res => res.data),
};

// AI Academic Assistant
export const aiAssistantApi = {
  chat: (message, conversationId = null) =>
    api.post('/ai-assistant/chat', { message, conversation_id: conversationId }).then(res => res.data),
  getConversations: () =>
    api.get('/ai-assistant/conversations').then(res => res.data),
  getMessages: (conversationId) =>
    api.get(`/ai-assistant/conversations/${conversationId}/messages`).then(res => res.data),
};

// Academic Analytics & Forecasting
export const analyticsApi = {
  getDashboard: () =>
    api.get('/analytics/dashboard').then(res => res.data),
  getFacultyWorkload: () =>
    api.get('/analytics/faculty-workload').then(res => res.data),
  getClassroomUtilization: () =>
    api.get('/analytics/classroom-utilization').then(res => res.data),
  getAttendanceTrends: () =>
    api.get('/analytics/attendance-trends').then(res => res.data),
};

// Reports & Document Exports (PDF & Excel)
export const reportsApi = {
  downloadSectionPdf: async (sectionId, date = '') => {
    const res = await api.get(`/reports/section/${sectionId}/pdf${date ? `?date=${date}` : ''}`, {
      responseType: 'blob'
    });
    const url = window.URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }));
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', `Section_${sectionId}_Timetable.pdf`);
    document.body.appendChild(link);
    link.click();
    link.remove();
  },
  downloadFacultyPdf: async (staffId) => {
    const res = await api.get(`/reports/faculty/${staffId}/pdf`, {
      responseType: 'blob'
    });
    const url = window.URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }));
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', `Faculty_${staffId}_Timetable.pdf`);
    document.body.appendChild(link);
    link.click();
    link.remove();
  },
  downloadMasterExcel: async (academicYear = '2026-27', semester = 1) => {
    const res = await api.get(`/reports/master/excel?academic_year=${academicYear}&semester=${semester}`, {
      responseType: 'blob'
    });
    const url = window.URL.createObjectURL(new Blob([res.data], {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    }));
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', `SRM_Master_Timetable_${academicYear}_Sem${semester}.xlsx`);
    document.body.appendChild(link);
    link.click();
    link.remove();
  },
};

// Notification Center
export const notificationsApi = {
  getNotifications: (unreadOnly = false) =>
    api.get(`/notifications?unread_only=${unreadOnly}`).then(res => res.data),
  getUnreadCount: () =>
    api.get('/notifications/unread-count').then(res => res.data),
  markRead: (id) =>
    api.post(`/notifications/${id}/read`).then(res => res.data),
  markAllRead: () =>
    api.post('/notifications/mark-all-read').then(res => res.data),
  broadcast: (payload) =>
    api.post('/notifications/broadcast', payload).then(res => res.data),
};

export default api;
