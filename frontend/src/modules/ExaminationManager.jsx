import React, { useState, useEffect } from 'react';
import { adminApi, examinationApi } from '../services/api';
import { useAuth } from '../context/AuthContext';
import {
  FileSpreadsheet,
  CalendarCheck,
  Users,
  Building,
  CheckCircle2,
  AlertCircle,
  Printer,
  RefreshCw,
  Search,
  Plus,
  Clock,
  GraduationCap,
  UserCheck
} from 'lucide-react';

const ExaminationManager = () => {
  const { user, profile } = useAuth();
  const userRole = user?.role || 'Student';
  const isCoordinator = ['Admin', 'SuperAdmin', 'AcademicAdmin', 'HOD', 'ExamCoordinator'].includes(userRole);

  const [activeTab, setActiveTab] = useState(isCoordinator ? 'sessions' : 'my-hallticket');
  const [sessions, setSessions] = useState([]);
  const [selectedSessionId, setSelectedSessionId] = useState('');
  const [classrooms, setClassrooms] = useState([]);
  const [selectedRoomId, setSelectedRoomId] = useState('');
  const [loading, setLoading] = useState(false);
  const [toastMessage, setToastMessage] = useState(null);

  // New Session Creation Form State
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newSessionForm, setNewSessionForm] = useState({
    name: 'End Semester Examinations 2026',
    academic_year: '2026-27',
    semester: 1,
    session_type: 'END_SEM',
    start_date: new Date(Date.now() + 7 * 86400000).toISOString().slice(0, 10),
    end_date: new Date(Date.now() + 21 * 86400000).toISOString().slice(0, 10)
  });

  // Seating Hall Chart State
  const [hallChartData, setHallChartData] = useState(null);

  // Student Hall Ticket State
  const [studentRegNumber, setStudentRegNumber] = useState(
    profile?.student?.roll_number || profile?.student?.registration_number || 'MCA2026001'
  );
  const [studentExamSchedule, setStudentExamSchedule] = useState(null);

  // Load baseline sessions & classrooms
  useEffect(() => {
    loadSessions();
    adminApi.getClassrooms().then(res => {
      setClassrooms(res);
      if (res.length > 0) setSelectedRoomId(String(res[0].id));
    }).catch(console.error);
  }, []);

  const loadSessions = async () => {
    try {
      const data = await examinationApi.getSessions();
      setSessions(data);
      if (data.length > 0 && !selectedSessionId) {
        setSelectedSessionId(String(data[0].id));
      }
    } catch (err) {
      console.error('Failed to load examination sessions:', err);
    }
  };

  // Create Session
  const handleCreateSession = async (e) => {
    e.preventDefault();
    setLoading(true);
    try {
      const created = await examinationApi.createSession(newSessionForm);
      setShowCreateModal(false);
      setToastMessage({ type: 'success', text: `Exam Session "${created.name}" created!` });
      loadSessions();
      setSelectedSessionId(String(created.id));
    } catch (err) {
      console.error('Failed to create session:', err);
      setToastMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to create exam session.' });
    } finally {
      setLoading(false);
      setTimeout(() => setToastMessage(null), 5000);
    }
  };

  // Generate Timetable & Seating Allocation
  const handleGenerateExamSchedule = async () => {
    if (!selectedSessionId) return;
    setLoading(true);
    try {
      const res = await examinationApi.generateSchedule(parseInt(selectedSessionId));
      setToastMessage({
        type: 'success',
        text: `${res.message} Scheduled ${res.exam_slots_generated} subjects and seated ${res.seated_students} students without hall clashes!`
      });
      loadSessions();
    } catch (err) {
      console.error('Failed to generate exam schedule:', err);
      setToastMessage({
        type: 'error',
        text: err.response?.data?.detail || 'Failed to optimize examination schedule.'
      });
    } finally {
      setLoading(false);
      setTimeout(() => setToastMessage(null), 6000);
    }
  };

  // Load Hall Seating Chart
  const handleLoadHallChart = async () => {
    if (!selectedSessionId || !selectedRoomId) return;
    setLoading(true);
    try {
      const data = await examinationApi.getHallChart(parseInt(selectedSessionId), parseInt(selectedRoomId));
      setHallChartData(data);
    } catch (err) {
      console.error('Failed to load hall chart:', err);
      setToastMessage({ type: 'error', text: 'No seating generated for this hall yet.' });
      setHallChartData(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (activeTab === 'hall-chart' && selectedSessionId && selectedRoomId) {
      handleLoadHallChart();
    }
  }, [activeTab, selectedSessionId, selectedRoomId]);

  // Load Student Hall Ticket
  const handleSearchStudentSchedule = async (e) => {
    if (e) e.preventDefault();
    if (!studentRegNumber) return;
    setLoading(true);
    try {
      const data = await examinationApi.getStudentSchedule(studentRegNumber);
      setStudentExamSchedule(data);
    } catch (err) {
      console.error('Failed to load student exam schedule:', err);
      setStudentExamSchedule(null);
      setToastMessage({ type: 'error', text: 'No examination hall ticket found for this registration number.' });
      setTimeout(() => setToastMessage(null), 5000);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (activeTab === 'my-hallticket' && studentRegNumber) {
      handleSearchStudentSchedule();
    }
  }, [activeTab]);

  return (
    <div className="space-y-6 md:space-y-8 animate-fade-in print:p-0">
      {/* Toast Alert */}
      {toastMessage && (
        <div
          className={`p-4 rounded-2xl flex items-center justify-between border shadow-lg print:hidden ${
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
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 print:hidden">
        <div>
          <h2 className="text-2xl md:text-3xl font-extrabold text-slate-900 dark:text-white tracking-tight flex items-center gap-3">
            <GraduationCap className="w-7 h-7 text-brand-600 dark:text-brand-400" />
            Examination & Seating Management
          </h2>
          <p className="text-slate-550 dark:text-slate-400 mt-1 text-sm md:text-base">
            End-sem scheduling, clash-free hall allocation, automated seating arrangements, and hall ticket issuance.
          </p>
        </div>

        {/* Tab Switchers */}
        <div className="flex items-center gap-1.5 p-1.5 bg-slate-200/60 dark:bg-slate-800/60 rounded-2xl border border-slate-300/50 dark:border-slate-700/50 self-start sm:self-auto">
          {isCoordinator && (
            <>
              <button
                onClick={() => setActiveTab('sessions')}
                className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${
                  activeTab === 'sessions'
                    ? 'bg-white dark:bg-slate-900 text-brand-600 dark:text-brand-400 shadow-sm'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900'
                }`}
              >
                Exam Sessions & Generator
              </button>
              <button
                onClick={() => setActiveTab('hall-chart')}
                className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${
                  activeTab === 'hall-chart'
                    ? 'bg-white dark:bg-slate-900 text-brand-600 dark:text-brand-400 shadow-sm'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900'
                }`}
              >
                Hall Seating Chart
              </button>
            </>
          )}

          <button
            onClick={() => setActiveTab('my-hallticket')}
            className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${
              activeTab === 'my-hallticket'
                ? 'bg-white dark:bg-slate-900 text-brand-600 dark:text-brand-400 shadow-sm'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900'
            }`}
          >
            Hall Ticket & Schedule
          </button>
        </div>
      </div>

      {/* TAB 1: SESSIONS & AUTOMATED GENERATOR */}
      {activeTab === 'sessions' && (
        <div className="space-y-6">
          <div className="glass-panel p-6 rounded-3xl border border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-4">
            <div>
              <h3 className="font-extrabold text-base text-slate-900 dark:text-white">
                Active Examination Sessions
              </h3>
              <p className="text-xs text-slate-500">
                Generate clash-free exam timetables, allocate university halls, and produce automated seat charts.
              </p>
            </div>

            <div className="flex items-center gap-3">
              <button
                onClick={() => setShowCreateModal(true)}
                className="flex items-center gap-1.5 px-4 py-2 text-xs font-bold rounded-xl bg-brand-600 hover:bg-brand-500 text-white shadow-md transition-all"
              >
                <Plus className="w-4 h-4" />
                New Examination Session
              </button>

              <button
                onClick={handleGenerateExamSchedule}
                disabled={loading || !selectedSessionId}
                className="flex items-center gap-2 px-4 py-2 text-xs font-bold rounded-xl bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white shadow-md shadow-purple-600/20 transition-all disabled:opacity-50"
              >
                <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
                {loading ? 'Optimizing Grid...' : 'Auto-Generate Exam Schedule & Seating'}
              </button>
            </div>
          </div>

          {/* Session Cards Grid */}
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {sessions.map((sess) => (
              <div
                key={sess.id}
                onClick={() => setSelectedSessionId(String(sess.id))}
                className={`glass-panel p-6 rounded-3xl border transition-all cursor-pointer relative overflow-hidden ${
                  selectedSessionId === String(sess.id)
                    ? 'border-brand-500 ring-2 ring-brand-500/20 bg-brand-50/20 dark:bg-brand-950/20'
                    : 'border-slate-200 dark:border-slate-800 hover:border-brand-400'
                }`}
              >
                <div className="flex items-center justify-between mb-3">
                  <span className="text-[10px] font-extrabold px-2.5 py-1 rounded-full bg-brand-500/10 text-brand-600 dark:text-brand-400 uppercase tracking-wider">
                    {sess.session_type} • Sem {sess.semester}
                  </span>
                  <span className="text-xs font-mono font-bold text-slate-400">
                    {sess.academic_year}
                  </span>
                </div>

                <h4 className="font-extrabold text-base text-slate-900 dark:text-white leading-snug">
                  {sess.name}
                </h4>

                <div className="mt-4 space-y-1.5 text-xs text-slate-600 dark:text-slate-400">
                  <div className="flex items-center gap-2">
                    <CalendarCheck className="w-3.5 h-3.5 text-slate-400" />
                    <span>Duration: {sess.start_date} to {sess.end_date}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <Clock className="w-3.5 h-3.5 text-slate-400" />
                    <span>Status: <strong className="uppercase text-brand-600">{sess.status || 'SCHEDULED'}</strong></span>
                  </div>
                </div>

                {selectedSessionId === String(sess.id) && (
                  <div className="mt-4 pt-3 border-t border-brand-500/20 flex items-center justify-between text-xs font-bold text-brand-600 dark:text-brand-400">
                    <span>Active Session for Hall Chart</span>
                    <CheckCircle2 className="w-4 h-4" />
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 2: SEATING HALL CHART */}
      {activeTab === 'hall-chart' && (
        <div className="space-y-6">
          <div className="glass-panel p-6 rounded-3xl border border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-4 print:hidden">
            <div className="flex items-center gap-4">
              <div>
                <label className="block text-xs font-bold text-slate-600 dark:text-slate-400 mb-1">
                  Examination Session
                </label>
                <select
                  value={selectedSessionId}
                  onChange={(e) => setSelectedSessionId(e.target.value)}
                  className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-xl px-3 py-1.5 text-xs font-semibold text-slate-800 dark:text-white focus:outline-none"
                >
                  {sessions.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-600 dark:text-slate-400 mb-1">
                  Examination Hall / Room
                </label>
                <select
                  value={selectedRoomId}
                  onChange={(e) => setSelectedRoomId(e.target.value)}
                  className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-xl px-3 py-1.5 text-xs font-semibold text-slate-800 dark:text-white focus:outline-none"
                >
                  {classrooms.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.room_number} ({r.building_name} - Capacity: {r.capacity})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <button
              onClick={() => window.print()}
              className="flex items-center gap-1.5 px-4 py-2 text-xs font-bold rounded-xl bg-slate-900 dark:bg-slate-100 text-white dark:text-slate-900 hover:opacity-90 shadow-sm"
            >
              <Printer className="w-4 h-4" />
              Print Hall Seating Chart
            </button>
          </div>

          {/* Hall Chart Content */}
          {hallChartData ? (
            <div className="glass-panel p-6 rounded-3xl border border-slate-200 dark:border-slate-800 space-y-6">
              <div className="flex items-center justify-between border-b border-slate-200 dark:border-slate-800 pb-4">
                <div>
                  <h3 className="font-extrabold text-lg text-slate-900 dark:text-white">
                    Hall Seating Chart — Room {hallChartData.room_number}
                  </h3>
                  <p className="text-xs text-slate-500 font-mono mt-0.5">
                    Building: {hallChartData.building_name} • Total Seated Students: {hallChartData.total_seated}
                  </p>
                </div>
                <div className="text-right">
                  <span className="text-xs font-bold px-3 py-1 rounded-full bg-green-500/10 text-green-600 dark:text-green-400 border border-green-500/20">
                    Clash-Free Verified
                  </span>
                </div>
              </div>

              {/* Seating Cards Grid */}
              <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3">
                {hallChartData.seats?.map((seat, idx) => (
                  <div
                    key={idx}
                    className="p-3 rounded-2xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700/80 flex flex-col justify-between text-center space-y-1 shadow-xs"
                  >
                    <span className="text-[10px] font-extrabold px-1.5 py-0.5 rounded-md bg-brand-500/15 text-brand-600 dark:text-brand-400 font-mono self-center">
                      {seat.seat_number}
                    </span>
                    <p className="text-xs font-bold text-slate-900 dark:text-white truncate">
                      {seat.student_name}
                    </p>
                    <p className="text-[10px] text-slate-500 font-mono">
                      {seat.roll_number}
                    </p>
                    <p className="text-[9px] text-purple-600 dark:text-purple-400 font-semibold truncate pt-1 border-t border-slate-200/60 dark:border-slate-700/60">
                      {seat.subject_code}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <div className="p-12 text-center text-slate-400">
              <Building className="w-12 h-12 mx-auto mb-3 opacity-30" />
              <p className="text-sm font-semibold">
                No students seated in this hall yet. Trigger "Auto-Generate Exam Schedule & Seating" above.
              </p>
            </div>
          )}
        </div>
      )}

      {/* TAB 3: STUDENT HALL TICKET */}
      {activeTab === 'my-hallticket' && (
        <div className="space-y-6">
          {/* Registration Search Bar */}
          <div className="glass-panel p-6 rounded-3xl border border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-4 print:hidden">
            <form onSubmit={handleSearchStudentSchedule} className="flex items-center gap-3 w-full sm:w-auto">
              <div>
                <label className="block text-xs font-bold text-slate-600 dark:text-slate-400 mb-1">
                  Registration / Roll Number
                </label>
                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    required
                    value={studentRegNumber}
                    onChange={(e) => setStudentRegNumber(e.target.value)}
                    placeholder="e.g. MCA2026001"
                    className="px-3 py-1.5 text-xs font-mono font-bold rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-slate-850 dark:text-white focus:outline-none focus:ring-2 focus:ring-brand-500"
                  />
                  <button
                    type="submit"
                    className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-bold rounded-xl bg-brand-600 hover:bg-brand-500 text-white shadow-sm"
                  >
                    <Search className="w-3.5 h-3.5" />
                    Lookup
                  </button>
                </div>
              </div>
            </form>

            {studentExamSchedule && (
              <button
                onClick={() => window.print()}
                className="flex items-center gap-1.5 px-4 py-2 text-xs font-bold rounded-xl bg-slate-900 dark:bg-slate-100 text-white dark:text-slate-900 hover:opacity-90 shadow-sm"
              >
                <Printer className="w-4 h-4" />
                Print Official Hall Ticket
              </button>
            )}
          </div>

          {/* Hall Ticket Card */}
          {studentExamSchedule ? (
            <div className="glass-panel p-8 rounded-3xl border-2 border-brand-500/40 shadow-xl space-y-6 bg-white dark:bg-slate-900">
              {/* Header */}
              <div className="flex items-center justify-between border-b-2 border-slate-200 dark:border-slate-800 pb-6">
                <div className="flex items-center gap-4">
                  <div className="w-14 h-14 rounded-2xl overflow-hidden border border-brand-500/30">
                    <img src="/timetable_logo.png" alt="SRM Logo" className="w-full h-full object-cover" />
                  </div>
                  <div>
                    <h3 className="font-black text-xl text-slate-900 dark:text-white uppercase tracking-tight">
                      SRM University — Hall Ticket
                    </h3>
                    <p className="text-xs text-brand-600 font-bold uppercase tracking-wider mt-0.5">
                      {studentExamSchedule.session_name}
                    </p>
                  </div>
                </div>

                <div className="text-right">
                  <span className="text-xs font-mono font-extrabold px-3 py-1 rounded-xl bg-purple-500/15 text-purple-700 dark:text-purple-300 border border-purple-500/20">
                    HT: {studentExamSchedule.hall_ticket_number || `HT-${studentRegNumber}`}
                  </span>
                </div>
              </div>

              {/* Student Metadata */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 p-4 rounded-2xl bg-slate-50 dark:bg-slate-800/40 border border-slate-200 dark:border-slate-700/80 text-xs">
                <div>
                  <span className="text-slate-400 font-bold uppercase text-[10px] block">Candidate Name</span>
                  <strong className="text-slate-900 dark:text-white text-sm">{studentExamSchedule.student_name}</strong>
                </div>
                <div>
                  <span className="text-slate-400 font-bold uppercase text-[10px] block">Registration No</span>
                  <strong className="text-slate-900 dark:text-white text-sm font-mono">{studentExamSchedule.registration_number}</strong>
                </div>
                <div>
                  <span className="text-slate-400 font-bold uppercase text-[10px] block">Section</span>
                  <strong className="text-slate-900 dark:text-white text-sm">{studentExamSchedule.section_name}</strong>
                </div>
                <div>
                  <span className="text-slate-400 font-bold uppercase text-[10px] block">Attendance Status</span>
                  <strong className="text-green-600 dark:text-green-400 text-sm">ELIGIBLE (Pass 75%)</strong>
                </div>
              </div>

              {/* Exam Schedule Table */}
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-xs md:text-sm">
                  <thead>
                    <tr className="bg-slate-100 dark:bg-slate-800 border-b border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-300 font-bold uppercase tracking-wider text-[11px]">
                      <th className="p-3">Date</th>
                      <th className="p-3">Session</th>
                      <th className="p-3">Subject Code</th>
                      <th className="p-3">Subject Name</th>
                      <th className="p-3">Hall</th>
                      <th className="p-3 text-center">Seat Number</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {studentExamSchedule.exams?.map((ex, idx) => (
                      <tr key={idx} className="hover:bg-slate-50 dark:hover:bg-slate-800/30">
                        <td className="p-3 font-mono font-bold text-slate-800 dark:text-slate-200">{ex.exam_date}</td>
                        <td className="p-3 font-semibold text-brand-600">{ex.session_time || '09:30 AM - 12:30 PM'}</td>
                        <td className="p-3 font-mono font-bold">{ex.subject_code}</td>
                        <td className="p-3 font-semibold text-slate-900 dark:text-white">{ex.subject_name}</td>
                        <td className="p-3 font-bold text-slate-800 dark:text-slate-200">{ex.room_number}</td>
                        <td className="p-3 text-center">
                          <span className="font-mono font-black text-brand-600 bg-brand-500/10 px-2.5 py-1 rounded-lg">
                            {ex.seat_number}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Instructions */}
              <div className="p-4 rounded-2xl bg-slate-50 dark:bg-slate-800/40 border border-slate-200 dark:border-slate-700/80 text-[11px] text-slate-550 dark:text-slate-400 space-y-1 leading-relaxed">
                <strong className="text-slate-800 dark:text-slate-200 block mb-1 uppercase font-bold text-xs">
                  Important Examination Instructions:
                </strong>
                <p>1. Candidates must carry this printed Hall Ticket along with their official SRM University Student ID card.</p>
                <p>2. Report to the allocated examination hall at least 20 minutes prior to session commencement.</p>
                <p>3. Electronic devices, smartwatches, and unauthorized materials are strictly prohibited.</p>
              </div>
            </div>
          ) : (
            <div className="p-12 text-center text-slate-400">
              <GraduationCap className="w-12 h-12 mx-auto mb-3 opacity-30" />
              <p className="text-sm font-semibold">
                Enter your registration number above and click "Lookup" to generate your exam hall ticket.
              </p>
            </div>
          )}
        </div>
      )}

      {/* Create Session Modal */}
      {showCreateModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-xs">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-3xl p-6 w-full max-w-md shadow-2xl">
            <h3 className="font-extrabold text-base text-slate-900 dark:text-white pb-3 border-b border-slate-200 dark:border-slate-800">
              Create New Examination Session
            </h3>
            <form onSubmit={handleCreateSession} className="space-y-4 mt-4">
              <div>
                <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                  Session Title
                </label>
                <input
                  type="text"
                  required
                  value={newSessionForm.name}
                  onChange={(e) => setNewSessionForm({ ...newSessionForm, name: e.target.value })}
                  className="w-full px-3 py-2 text-xs rounded-xl bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-850 dark:text-white focus:outline-none focus:ring-2 focus:ring-brand-500"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                    Academic Year
                  </label>
                  <input
                    type="text"
                    required
                    value={newSessionForm.academic_year}
                    onChange={(e) => setNewSessionForm({ ...newSessionForm, academic_year: e.target.value })}
                    className="w-full px-3 py-2 text-xs rounded-xl bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-850 dark:text-white focus:outline-none focus:ring-2 focus:ring-brand-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                    Semester
                  </label>
                  <input
                    type="number"
                    required
                    value={newSessionForm.semester}
                    onChange={(e) => setNewSessionForm({ ...newSessionForm, semester: parseInt(e.target.value) })}
                    className="w-full px-3 py-2 text-xs rounded-xl bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-850 dark:text-white focus:outline-none focus:ring-2 focus:ring-brand-500"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                    Start Date
                  </label>
                  <input
                    type="date"
                    required
                    value={newSessionForm.start_date}
                    onChange={(e) => setNewSessionForm({ ...newSessionForm, start_date: e.target.value })}
                    className="w-full px-3 py-2 text-xs rounded-xl bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-850 dark:text-white focus:outline-none focus:ring-2 focus:ring-brand-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                    End Date
                  </label>
                  <input
                    type="date"
                    required
                    value={newSessionForm.end_date}
                    onChange={(e) => setNewSessionForm({ ...newSessionForm, end_date: e.target.value })}
                    className="w-full px-3 py-2 text-xs rounded-xl bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-850 dark:text-white focus:outline-none focus:ring-2 focus:ring-brand-500"
                  />
                </div>
              </div>

              <div className="flex items-center justify-end gap-2 pt-3 border-t border-slate-200 dark:border-slate-800">
                <button
                  type="button"
                  onClick={() => setShowCreateModal(false)}
                  className="px-4 py-2 text-xs font-bold text-slate-650 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 rounded-xl"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={loading}
                  className="px-4 py-2 text-xs font-bold text-white bg-brand-600 hover:bg-brand-500 rounded-xl shadow-md transition-all"
                >
                  Create Session
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default ExaminationManager;
