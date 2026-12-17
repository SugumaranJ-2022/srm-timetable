import React, { useState, useEffect } from 'react';
import { adminApi, attendanceApi } from '../services/api';
import { useAuth } from '../context/AuthContext';
import {
  UserCheck,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  Clock,
  Calendar,
  Users,
  FileCheck,
  Search,
  Filter,
  Send,
  ShieldAlert,
  ChevronRight,
  TrendingUp,
  AlertCircle
} from 'lucide-react';

const AttendanceManager = () => {
  const { user, profile } = useAuth();
  const userRole = user?.role || 'Student';

  // State for Navigation / Tabs
  const [activeTab, setActiveTab] = useState(
    ['Admin', 'SuperAdmin', 'AcademicAdmin', 'HOD'].includes(userRole)
      ? 'shortages'
      : userRole === 'Staff'
      ? 'mark'
      : 'my-attendance'
  );

  // Common Metadata
  const [sections, setSections] = useState([]);
  const [subjects, setSubjects] = useState([]);
  const [students, setStudents] = useState([]);
  const [loading, setLoading] = useState(false);
  const [toastMessage, setToastMessage] = useState(null);

  // Faculty Attendance Marking State
  const [selectedSectionId, setSelectedSectionId] = useState('');
  const [selectedSubjectId, setSelectedSubjectId] = useState('');
  const [markingDate, setMarkingDate] = useState(() =>
    new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date())
  );
  const [periodNumber, setPeriodNumber] = useState(1);
  const [attendanceSheet, setAttendanceSheet] = useState([]);
  const [submittingMarking, setSubmittingMarking] = useState(false);

  // Student Attendance View State
  const [studentSummary, setStudentSummary] = useState(null);
  const [showCorrectionModal, setShowCorrectionModal] = useState(false);
  const [correctionForm, setCorrectionForm] = useState({
    session_id: '',
    requested_status: 'PRESENT',
    reason: ''
  });

  // HOD / Admin View State
  const [shortagesList, setShortagesList] = useState([]);
  const [threshold, setThreshold] = useState(75.0);
  const [pendingCorrections, setPendingCorrections] = useState([]);

  // Load baseline metadata
  useEffect(() => {
    const loadBasics = async () => {
      try {
        const [secs, subs, studs] = await Promise.all([
          adminApi.getSections(),
          adminApi.getSubjects(),
          adminApi.getStudents()
        ]);
        setSections(secs);
        setSubjects(subs);
        setStudents(studs);

        if (secs.length > 0 && !selectedSectionId) {
          setSelectedSectionId(String(secs[0].id));
        }
        if (subs.length > 0 && !selectedSubjectId) {
          setSelectedSubjectId(String(subs[0].id));
        }
      } catch (err) {
        console.error('Failed to load attendance basics:', err);
      }
    };
    loadBasics();
  }, []);

  // Set student summary when student logs in
  useEffect(() => {
    if (userRole === 'Student' && profile?.student?.id) {
      loadStudentSummary(profile.student.id);
    }
  }, [userRole, profile]);

  // Load Shortages for HOD/Admin
  useEffect(() => {
    if (['Admin', 'SuperAdmin', 'AcademicAdmin', 'HOD'].includes(userRole) && activeTab === 'shortages') {
      loadShortages();
    }
  }, [userRole, activeTab, threshold]);

  const loadShortages = async () => {
    setLoading(true);
    try {
      const data = await attendanceApi.getShortages(threshold);
      setShortagesList(data.shortages || []);
    } catch (err) {
      console.error('Failed to load shortages:', err);
    } finally {
      setLoading(false);
    }
  };

  const loadStudentSummary = async (studentId) => {
    setLoading(true);
    try {
      const summary = await attendanceApi.getStudentSummary(studentId);
      setStudentSummary(summary);
    } catch (err) {
      console.error('Failed to load student summary:', err);
    } finally {
      setLoading(false);
    }
  };

  // Populate Attendance Sheet when Section is picked
  useEffect(() => {
    if (!selectedSectionId) return;
    const sectionStudents = students.filter(
      (s) => s.section_id === parseInt(selectedSectionId)
    );
    setAttendanceSheet(
      sectionStudents.map((st) => ({
        student_id: st.id,
        name: st.name || st.user?.email?.split('@')[0],
        roll_number: st.roll_number || st.registration_number || `REG-${st.id}`,
        status: 'PRESENT',
        remarks: ''
      }))
    );
  }, [selectedSectionId, students]);

  const handleSetAllStatus = (newStatus) => {
    setAttendanceSheet((prev) =>
      prev.map((item) => ({ ...item, status: newStatus }))
    );
  };

  const handleToggleStudentStatus = (studentId, status) => {
    setAttendanceSheet((prev) =>
      prev.map((item) =>
        item.student_id === studentId ? { ...item, status } : item
      )
    );
  };

  const handleSaveAttendance = async (e) => {
    e.preventDefault();
    if (!selectedSectionId || !selectedSubjectId || attendanceSheet.length === 0) {
      setToastMessage({ type: 'error', text: 'Please select a valid section and subject with students.' });
      return;
    }

    setSubmittingMarking(true);
    try {
      // 1. Create or get session
      const session = await attendanceApi.createSession({
        section_id: parseInt(selectedSectionId),
        subject_id: parseInt(selectedSubjectId),
        staff_id: profile?.staff?.id || 1,
        session_date: markingDate,
        period_number: parseInt(periodNumber),
        topic_covered: 'Curriculum Teaching & Class Session'
      });

      // 2. Submit Bulk records
      await attendanceApi.markBulk({
        session_id: session.id,
        records: attendanceSheet.map((item) => ({
          student_id: item.student_id,
          status: item.status,
          remarks: item.remarks
        }))
      });

      setToastMessage({
        type: 'success',
        text: `Attendance saved successfully for ${attendanceSheet.length} students!`
      });
    } catch (err) {
      console.error('Failed to save attendance:', err);
      setToastMessage({
        type: 'error',
        text: err.response?.data?.detail || 'Failed to submit attendance session.'
      });
    } finally {
      setSubmittingMarking(false);
      setTimeout(() => setToastMessage(null), 5000);
    }
  };

  const handleSubmitCorrection = async (e) => {
    e.preventDefault();
    if (!correctionForm.session_id || !correctionForm.reason) return;
    try {
      await attendanceApi.submitCorrection({
        session_id: parseInt(correctionForm.session_id),
        requested_status: correctionForm.requested_status,
        reason: correctionForm.reason
      });
      setShowCorrectionModal(false);
      setCorrectionForm({ session_id: '', requested_status: 'PRESENT', reason: '' });
      setToastMessage({
        type: 'success',
        text: 'Attendance correction submitted to HOD for review!'
      });
      setTimeout(() => setToastMessage(null), 5000);
    } catch (err) {
      console.error('Failed to submit correction:', err);
      setToastMessage({
        type: 'error',
        text: err.response?.data?.detail || 'Failed to submit correction request.'
      });
    }
  };

  // Stats calculation
  const totalInSheet = attendanceSheet.length;
  const presentCount = attendanceSheet.filter((s) => s.status === 'PRESENT').length;
  const absentCount = attendanceSheet.filter((s) => s.status === 'ABSENT').length;
  const lateCount = attendanceSheet.filter((s) => s.status === 'LATE').length;

  return (
    <div className="space-y-6 md:space-y-8 animate-fade-in">
      {/* Toast Notification Banner */}
      {toastMessage && (
        <div
          className={`p-4 rounded-2xl flex items-center justify-between border shadow-lg ${
            toastMessage.type === 'success'
              ? 'bg-green-500/10 text-green-700 dark:text-green-300 border-green-500/20'
              : 'bg-red-500/10 text-red-700 dark:text-red-300 border-red-500/20'
          }`}
        >
          <div className="flex items-center gap-2.5">
            {toastMessage.type === 'success' ? (
              <CheckCircle2 className="w-5 h-5 text-green-600 shrink-0" />
            ) : (
              <AlertCircle className="w-5 h-5 text-red-600 shrink-0" />
            )}
            <span className="text-sm font-semibold">{toastMessage.text}</span>
          </div>
          <button
            onClick={() => setToastMessage(null)}
            className="text-xs font-bold hover:underline opacity-80"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl md:text-3xl font-extrabold text-slate-900 dark:text-white tracking-tight flex items-center gap-3">
            <UserCheck className="w-7 h-7 text-brand-600 dark:text-brand-400" />
            Student Attendance Management
          </h2>
          <p className="text-slate-550 dark:text-slate-400 mt-1 text-sm md:text-base">
            Track daily lecture attendance, monitor &lt; 75% examination eligibility shortages, and process corrections.
          </p>
        </div>

        {/* Tab Switchers */}
        <div className="flex items-center gap-1.5 p-1.5 bg-slate-200/60 dark:bg-slate-800/60 rounded-2xl border border-slate-300/50 dark:border-slate-700/50 self-start sm:self-auto">
          {['Admin', 'SuperAdmin', 'AcademicAdmin', 'HOD', 'Staff'].includes(userRole) && (
            <button
              onClick={() => setActiveTab('mark')}
              className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${
                activeTab === 'mark'
                  ? 'bg-white dark:bg-slate-900 text-brand-600 dark:text-brand-400 shadow-sm'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900'
              }`}
            >
              Mark Class Attendance
            </button>
          )}

          {['Admin', 'SuperAdmin', 'AcademicAdmin', 'HOD'].includes(userRole) && (
            <button
              onClick={() => setActiveTab('shortages')}
              className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${
                activeTab === 'shortages'
                  ? 'bg-white dark:bg-slate-900 text-brand-600 dark:text-brand-400 shadow-sm'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900'
              }`}
            >
              Shortage Watchlist (&lt; 75%)
            </button>
          )}

          <button
            onClick={() => {
              setActiveTab('my-attendance');
              if (profile?.student?.id) loadStudentSummary(profile.student.id);
            }}
            className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${
              activeTab === 'my-attendance'
                ? 'bg-white dark:bg-slate-900 text-brand-600 dark:text-brand-400 shadow-sm'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900'
            }`}
          >
            My Attendance Report
          </button>
        </div>
      </div>

      {/* VIEW 1: FACULTY CLASS MARKING */}
      {activeTab === 'mark' && (
        <div className="space-y-6">
          {/* Controls Bar */}
          <div className="glass-panel p-6 rounded-3xl border border-slate-200 dark:border-slate-800 grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-600 dark:text-slate-400 mb-1.5">
                Section
              </label>
              <select
                value={selectedSectionId}
                onChange={(e) => setSelectedSectionId(e.target.value)}
                className="w-full bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-xl px-3 py-2 text-xs md:text-sm text-slate-850 dark:text-white focus:outline-none focus:ring-2 focus:ring-brand-500"
              >
                {sections.map((sec) => (
                  <option key={sec.id} value={sec.id}>
                    {sec.name} (Sem {sec.semester})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-600 dark:text-slate-400 mb-1.5">
                Subject
              </label>
              <select
                value={selectedSubjectId}
                onChange={(e) => setSelectedSubjectId(e.target.value)}
                className="w-full bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-xl px-3 py-2 text-xs md:text-sm text-slate-850 dark:text-white focus:outline-none focus:ring-2 focus:ring-brand-500"
              >
                {subjects.map((sub) => (
                  <option key={sub.id} value={sub.id}>
                    {sub.code} - {sub.name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-600 dark:text-slate-400 mb-1.5">
                Session Date
              </label>
              <input
                type="date"
                value={markingDate}
                onChange={(e) => setMarkingDate(e.target.value)}
                className="w-full bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-xl px-3 py-2 text-xs md:text-sm text-slate-850 dark:text-white focus:outline-none focus:ring-2 focus:ring-brand-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-600 dark:text-slate-400 mb-1.5">
                Class Period
              </label>
              <select
                value={periodNumber}
                onChange={(e) => setPeriodNumber(parseInt(e.target.value))}
                className="w-full bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-xl px-3 py-2 text-xs md:text-sm text-slate-850 dark:text-white focus:outline-none focus:ring-2 focus:ring-brand-500"
              >
                {[1, 2, 3, 5, 6].map((p) => (
                  <option key={p} value={p}>
                    Period {p} ({p === 1 ? '08:15 - 09:00' : p === 2 ? '09:00 - 09:45' : p === 3 ? '09:45 - 10:30' : p === 5 ? '11:00 - 11:45' : '11:45 - 12:30'})
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* KPI Mini-Bar & Quick Action Buttons */}
          <div className="flex flex-wrap items-center justify-between gap-4 p-4 rounded-2xl bg-slate-100/80 dark:bg-slate-800/40 border border-slate-200 dark:border-slate-700/80">
            <div className="flex items-center gap-4 text-xs font-bold">
              <span className="text-slate-600 dark:text-slate-400">
                Total Students: <strong className="text-slate-900 dark:text-white">{totalInSheet}</strong>
              </span>
              <span className="text-green-600 dark:text-green-400 flex items-center gap-1">
                <CheckCircle2 className="w-3.5 h-3.5" /> Present: <strong>{presentCount}</strong>
              </span>
              <span className="text-red-600 dark:text-red-400 flex items-center gap-1">
                <XCircle className="w-3.5 h-3.5" /> Absent: <strong>{absentCount}</strong>
              </span>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => handleSetAllStatus('PRESENT')}
                className="px-3 py-1.5 text-xs font-bold rounded-xl bg-green-500/10 text-green-700 dark:text-green-400 border border-green-500/20 hover:bg-green-500/20 transition-all"
              >
                All Present
              </button>
              <button
                type="button"
                onClick={() => handleSetAllStatus('ABSENT')}
                className="px-3 py-1.5 text-xs font-bold rounded-xl bg-red-500/10 text-red-700 dark:text-red-400 border border-red-500/20 hover:bg-red-500/20 transition-all"
              >
                All Absent
              </button>
              <button
                onClick={handleSaveAttendance}
                disabled={submittingMarking || totalInSheet === 0}
                className="flex items-center gap-2 px-4 py-2 text-xs font-bold rounded-xl bg-brand-600 hover:bg-brand-500 text-white shadow-md shadow-brand-600/20 transition-all disabled:opacity-50"
              >
                <FileCheck className="w-4 h-4" />
                {submittingMarking ? 'Saving Records...' : 'Save Attendance Session'}
              </button>
            </div>
          </div>

          {/* Attendance Table */}
          <div className="glass-panel rounded-3xl border border-slate-200 dark:border-slate-800 overflow-hidden shadow-sm">
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs md:text-sm">
                <thead>
                  <tr className="bg-slate-100/70 dark:bg-slate-800/60 border-b border-slate-200 dark:border-slate-700/80 text-slate-700 dark:text-slate-300 font-bold uppercase tracking-wider text-[11px]">
                    <th className="p-4">#</th>
                    <th className="p-4">Roll Number</th>
                    <th className="p-4">Student Name</th>
                    <th className="p-4 text-center">Attendance Status</th>
                    <th className="p-4">Remarks</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
                  {attendanceSheet.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="p-8 text-center text-slate-400">
                        No students enrolled in this section.
                      </td>
                    </tr>
                  ) : (
                    attendanceSheet.map((st, idx) => (
                      <tr key={st.student_id} className="hover:bg-slate-50 dark:hover:bg-slate-800/30 transition-colors">
                        <td className="p-4 font-mono text-slate-400 text-xs">{idx + 1}</td>
                        <td className="p-4 font-mono font-bold text-slate-800 dark:text-slate-200">
                          {st.roll_number}
                        </td>
                        <td className="p-4 font-semibold text-slate-900 dark:text-white">
                          {st.name}
                        </td>
                        <td className="p-4">
                          <div className="flex items-center justify-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => handleToggleStudentStatus(st.student_id, 'PRESENT')}
                              className={`px-3 py-1 rounded-lg text-xs font-bold transition-all ${
                                st.status === 'PRESENT'
                                  ? 'bg-green-600 text-white shadow-xs'
                                  : 'bg-slate-100 dark:bg-slate-800 text-slate-500 hover:bg-green-50 hover:text-green-600'
                              }`}
                            >
                              P
                            </button>
                            <button
                              type="button"
                              onClick={() => handleToggleStudentStatus(st.student_id, 'ABSENT')}
                              className={`px-3 py-1 rounded-lg text-xs font-bold transition-all ${
                                st.status === 'ABSENT'
                                  ? 'bg-red-600 text-white shadow-xs'
                                  : 'bg-slate-100 dark:bg-slate-800 text-slate-500 hover:bg-red-50 hover:text-red-600'
                              }`}
                            >
                              A
                            </button>
                            <button
                              type="button"
                              onClick={() => handleToggleStudentStatus(st.student_id, 'LATE')}
                              className={`px-3 py-1 rounded-lg text-xs font-bold transition-all ${
                                st.status === 'LATE'
                                  ? 'bg-amber-500 text-white shadow-xs'
                                  : 'bg-slate-100 dark:bg-slate-800 text-slate-500 hover:bg-amber-50 hover:text-amber-600'
                              }`}
                            >
                              L
                            </button>
                          </div>
                        </td>
                        <td className="p-4">
                          <input
                            type="text"
                            placeholder="Optional remark..."
                            value={st.remarks || ''}
                            onChange={(e) => {
                              const val = e.target.value;
                              setAttendanceSheet((prev) =>
                                prev.map((item) =>
                                  item.student_id === st.student_id ? { ...item, remarks: val } : item
                                )
                              );
                            }}
                            className="w-full bg-transparent border-b border-slate-200 dark:border-slate-700 focus:border-brand-500 text-xs px-1 py-0.5 focus:outline-none"
                          />
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* VIEW 2: HOD / ADMIN SHORTAGE MONITOR */}
      {activeTab === 'shortages' && (
        <div className="space-y-6">
          {/* Threshold Filter Bar */}
          <div className="glass-panel p-6 rounded-3xl border border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <ShieldAlert className="w-6 h-6 text-red-500" />
              <div>
                <h3 className="font-extrabold text-base text-slate-900 dark:text-white">
                  University Attendance Shortage Monitor
                </h3>
                <p className="text-xs text-slate-500">
                  Identifying students with attendance below mandatory threshold for university examinations.
                </p>
              </div>
            </div>

            <div className="flex items-center gap-3">
              <label className="text-xs font-bold text-slate-700 dark:text-slate-300">
                Shortage Threshold:
              </label>
              <select
                value={threshold}
                onChange={(e) => setThreshold(parseFloat(e.target.value))}
                className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-xl px-3 py-1.5 text-xs font-bold text-brand-600 dark:text-brand-400 focus:outline-none"
              >
                <option value={75.0}>75% (Mandatory University Rule)</option>
                <option value={80.0}>80% (Warning Buffer)</option>
                <option value={65.0}>65% (Condonation Limit)</option>
              </select>
              <button
                onClick={loadShortages}
                className="px-3 py-1.5 text-xs font-bold rounded-xl bg-slate-200 dark:bg-slate-800 text-slate-800 dark:text-slate-200 hover:bg-slate-300"
              >
                Refresh
              </button>
            </div>
          </div>

          {/* Shortages Table */}
          <div className="glass-panel rounded-3xl border border-slate-200 dark:border-slate-800 overflow-hidden shadow-sm">
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs md:text-sm">
                <thead>
                  <tr className="bg-slate-100/70 dark:bg-slate-800/60 border-b border-slate-200 dark:border-slate-700/80 text-slate-700 dark:text-slate-300 font-bold uppercase tracking-wider text-[11px]">
                    <th className="p-4">Student</th>
                    <th className="p-4">Roll Number</th>
                    <th className="p-4">Section</th>
                    <th className="p-4">Subject</th>
                    <th className="p-4 text-center">Attended / Total</th>
                    <th className="p-4 text-center">Percentage</th>
                    <th className="p-4 text-center">Shortage Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
                  {shortagesList.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="p-8 text-center text-slate-400">
                        {loading ? 'Checking records...' : `No students found below ${threshold}% attendance threshold. Excellent!`}
                      </td>
                    </tr>
                  ) : (
                    shortagesList.map((item, idx) => (
                      <tr key={idx} className="hover:bg-red-50/20 dark:hover:bg-red-950/10 transition-colors">
                        <td className="p-4 font-bold text-slate-900 dark:text-white">
                          {item.student_name}
                        </td>
                        <td className="p-4 font-mono text-slate-600 dark:text-slate-400">
                          {item.roll_number}
                        </td>
                        <td className="p-4 font-medium text-slate-700 dark:text-slate-300">
                          {item.section_name}
                        </td>
                        <td className="p-4 font-medium text-slate-700 dark:text-slate-300">
                          {item.subject_code} - {item.subject_name}
                        </td>
                        <td className="p-4 text-center font-mono font-bold">
                          {item.attended_classes} / {item.total_classes}
                        </td>
                        <td className="p-4 text-center">
                          <span className="font-extrabold text-red-600 dark:text-red-400 text-sm">
                            {item.attendance_percentage}%
                          </span>
                        </td>
                        <td className="p-4 text-center">
                          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[10px] font-extrabold bg-red-500/10 text-red-600 dark:text-red-400 border border-red-500/20">
                            <AlertTriangle className="w-3 h-3" />
                            EXAM INELIGIBLE
                          </span>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* VIEW 3: STUDENT / SELF ATTENDANCE REPORT */}
      {activeTab === 'my-attendance' && (
        <div className="space-y-6">
          {studentSummary ? (
            <>
              {/* Overall Summary Card */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                <div className="glass-panel p-6 rounded-3xl border border-slate-200 dark:border-slate-800 md:col-span-2 flex items-center justify-between">
                  <div>
                    <span className="text-xs font-bold text-slate-400 uppercase tracking-wider">
                      Student Attendance Overview
                    </span>
                    <h3 className="text-xl font-extrabold text-slate-900 dark:text-white mt-1">
                      {studentSummary.student_name}
                    </h3>
                    <p className="text-xs text-slate-500 font-mono mt-0.5">
                      Roll Number: {studentSummary.roll_number} • Section: {studentSummary.section_name}
                    </p>
                    <div className="mt-4 flex items-center gap-4 text-xs font-bold">
                      <span className="text-slate-600 dark:text-slate-400">
                        Total Sessions: <strong>{studentSummary.total_classes}</strong>
                      </span>
                      <span className="text-green-600 dark:text-green-400">
                        Attended: <strong>{studentSummary.total_attended}</strong>
                      </span>
                    </div>
                  </div>

                  <div className="text-center p-4 rounded-2xl bg-slate-100 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700/80">
                    <div
                      className={`text-3xl font-black ${
                        studentSummary.overall_percentage >= 75
                          ? 'text-green-600 dark:text-green-400'
                          : 'text-red-600 dark:text-red-400'
                      }`}
                    >
                      {studentSummary.overall_percentage}%
                    </div>
                    <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider mt-1 block">
                      Overall Aggregate
                    </span>
                  </div>
                </div>

                {/* Eligibility Banner */}
                <div
                  className={`p-6 rounded-3xl border flex flex-col justify-between ${
                    studentSummary.overall_percentage >= 75
                      ? 'bg-green-500/10 border-green-500/20 text-green-800 dark:text-green-300'
                      : 'bg-red-500/10 border-red-500/20 text-red-800 dark:text-red-300'
                  }`}
                >
                  <div>
                    <div className="flex items-center gap-2">
                      {studentSummary.overall_percentage >= 75 ? (
                        <CheckCircle2 className="w-5 h-5 text-green-600" />
                      ) : (
                        <AlertTriangle className="w-5 h-5 text-red-600" />
                      )}
                      <h4 className="font-extrabold text-sm">
                        {studentSummary.overall_percentage >= 75
                          ? 'Eligible for End-Sem Examinations'
                          : 'Attendance Shortage Alert!'}
                      </h4>
                    </div>
                    <p className="text-xs mt-2 leading-relaxed opacity-90">
                      {studentSummary.overall_percentage >= 75
                        ? 'Your attendance meets SRM University criteria for end-semester examinations without penalty.'
                        : 'Your overall attendance is below the mandatory 75% limit. Submit a correction request with proof immediately.'}
                    </p>
                  </div>

                  <button
                    onClick={() => setShowCorrectionModal(true)}
                    className="mt-4 px-3 py-2 text-xs font-bold rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-slate-850 dark:text-white hover:bg-slate-50 transition-all self-start"
                  >
                    Request Attendance Correction
                  </button>
                </div>
              </div>

              {/* Subject-Wise Attendance Breakdown */}
              <div className="glass-panel rounded-3xl border border-slate-200 dark:border-slate-800 overflow-hidden shadow-sm">
                <div className="p-5 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
                  <h4 className="font-bold text-sm text-slate-900 dark:text-white">
                    Subject-Wise Attendance Distribution
                  </h4>
                  <span className="text-xs text-slate-500 font-semibold">Min 75% Required</span>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-left border-collapse text-xs md:text-sm">
                    <thead>
                      <tr className="bg-slate-100/70 dark:bg-slate-800/60 border-b border-slate-200 dark:border-slate-700/80 text-slate-700 dark:text-slate-300 font-bold uppercase tracking-wider text-[11px]">
                        <th className="p-4">Subject</th>
                        <th className="p-4 text-center">Conducted</th>
                        <th className="p-4 text-center">Attended</th>
                        <th className="p-4 text-center">Attendance %</th>
                        <th className="p-4 text-center">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
                      {studentSummary.subjects?.length === 0 ? (
                        <tr>
                          <td colSpan={5} className="p-6 text-center text-slate-400">
                            No subject session records available yet.
                          </td>
                        </tr>
                      ) : (
                        studentSummary.subjects?.map((sub, idx) => {
                          const pct = sub.percentage || 0;
                          const isSafe = pct >= 75;
                          return (
                            <tr key={idx} className="hover:bg-slate-50 dark:hover:bg-slate-800/30 transition-colors">
                              <td className="p-4">
                                <p className="font-bold text-slate-900 dark:text-white">{sub.subject_name}</p>
                                <p className="text-[10px] text-slate-500 font-mono">{sub.subject_code}</p>
                              </td>
                              <td className="p-4 text-center font-mono font-bold text-slate-700 dark:text-slate-300">
                                {sub.conducted}
                              </td>
                              <td className="p-4 text-center font-mono font-bold text-green-600 dark:text-green-400">
                                {sub.attended}
                              </td>
                              <td className="p-4 text-center">
                                <div className="inline-flex items-center gap-2">
                                  <div className="w-20 bg-slate-200 dark:bg-slate-700 h-2 rounded-full overflow-hidden">
                                    <div
                                      className={`h-full rounded-full ${
                                        isSafe ? 'bg-green-500' : 'bg-red-500'
                                      }`}
                                      style={{ width: `${Math.min(100, pct)}%` }}
                                    />
                                  </div>
                                  <span className={`font-mono font-extrabold ${isSafe ? 'text-green-600' : 'text-red-600'}`}>
                                    {pct}%
                                  </span>
                                </div>
                              </td>
                              <td className="p-4 text-center">
                                <span
                                  className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                                    isSafe
                                      ? 'bg-green-500/10 text-green-600 border border-green-500/20'
                                      : 'bg-red-500/10 text-red-600 border border-red-500/20'
                                  }`}
                                >
                                  {isSafe ? 'Eligible' : 'Shortage'}
                                </span>
                              </td>
                            </tr>
                          );
                        })
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          ) : (
            <div className="p-12 text-center text-slate-400">
              <UserCheck className="w-12 h-12 mx-auto mb-3 opacity-30" />
              <p className="text-sm font-semibold">
                {userRole === 'Student'
                  ? 'Loading your academic attendance profile...'
                  : 'Select a student record to inspect individual attendance summary.'}
              </p>
            </div>
          )}
        </div>
      )}

      {/* Attendance Correction Modal */}
      {showCorrectionModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-xs">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-3xl p-6 w-full max-w-md shadow-2xl">
            <h3 className="font-extrabold text-base text-slate-900 dark:text-white pb-3 border-b border-slate-200 dark:border-slate-800">
              Submit Attendance Correction Request
            </h3>
            <form onSubmit={handleSubmitCorrection} className="space-y-4 mt-4">
              <div>
                <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                  Session ID (or Lecture Period)
                </label>
                <input
                  type="number"
                  required
                  placeholder="e.g. 1"
                  value={correctionForm.session_id}
                  onChange={(e) => setCorrectionForm({ ...correctionForm, session_id: e.target.value })}
                  className="w-full px-3 py-2 text-xs rounded-xl bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-850 dark:text-white focus:outline-none focus:ring-2 focus:ring-brand-500"
                />
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                  Requested Attendance Status
                </label>
                <select
                  value={correctionForm.requested_status}
                  onChange={(e) => setCorrectionForm({ ...correctionForm, requested_status: e.target.value })}
                  className="w-full px-3 py-2 text-xs rounded-xl bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-850 dark:text-white focus:outline-none focus:ring-2 focus:ring-brand-500"
                >
                  <option value="PRESENT">Present (On-Duty / Hospital / Late Correction)</option>
                  <option value="EXCUSED">Medical Leave / Official University Duty</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                  Reason / Document Justification
                </label>
                <textarea
                  required
                  rows={3}
                  placeholder="Explain why you were absent or provide medical certificate reference..."
                  value={correctionForm.reason}
                  onChange={(e) => setCorrectionForm({ ...correctionForm, reason: e.target.value })}
                  className="w-full px-3 py-2 text-xs rounded-xl bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-850 dark:text-white focus:outline-none focus:ring-2 focus:ring-brand-500"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-3 border-t border-slate-200 dark:border-slate-800">
                <button
                  type="button"
                  onClick={() => setShowCorrectionModal(false)}
                  className="px-4 py-2 text-xs font-bold text-slate-650 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 rounded-xl"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 text-xs font-bold text-white bg-brand-600 hover:bg-brand-500 rounded-xl shadow-md transition-all"
                >
                  Submit to HOD
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default AttendanceManager;
