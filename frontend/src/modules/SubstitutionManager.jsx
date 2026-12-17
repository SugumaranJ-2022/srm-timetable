import React, { useState, useEffect } from 'react';
import { adminApi, timetableApi, leaveApi } from '../services/api';
import { useAuth } from '../context/AuthContext';
import {
  UserCheck,
  Calendar,
  AlertTriangle,
  CheckCircle,
  Clock,
  MapPin,
  Users,
  BookOpen,
  Trash2,
  AlertCircle,
  Zap,
  Cpu,
  Layers,
  Award,
  Check,
  X
} from 'lucide-react';

const getIstTodayISO = () =>
  new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date());

const formatDMY = (isoStr) => {
  if (!isoStr || typeof isoStr !== 'string') return '';
  const parts = isoStr.split('-');
  if (parts.length !== 3) return isoStr;
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
};

const SubstitutionManager = () => {
  const { user, profile } = useAuth();
  const isStaffOnly = user?.role === 'Staff';
  const ownStaffProfile = profile?.staff_profile || profile?.staff || null;

  const [facultyList, setFacultyList] = useState([]);
  const [selectedFacultyId, setSelectedFacultyId] = useState('');
  const [selectedDate, setSelectedDate] = useState(getIstTodayISO);
  const [teacherSchedule, setTeacherSchedule] = useState([]);
  const [substitutionsLog, setSubstitutionsLog] = useState([]);
  const [loadingSchedule, setLoadingSchedule] = useState(false);
  const [loadingLog, setLoadingLog] = useState(false);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');
  
  // Mapping for selected substitute candidate per period
  const [selectedSubstitutes, setSelectedSubstitutes] = useState({}); // { period_id: staff_id }

  // AI Smart Substitution State
  const [aiModalOpen, setAiModalOpen] = useState(false);
  const [aiLoading, setAiLoading] = useState(false);
  const [aiResult, setAiResult] = useState(null);

  // Leave Request & Admin Approval States
  const [leaveType, setLeaveType] = useState('Medical');
  const [leaveMode, setLeaveMode] = useState('hours'); // 'hours' (1-2 hrs) | 'days' (1-2+ days)
  const [leaveEndDate, setLeaveEndDate] = useState(getIstTodayISO);
  const [leaveReason, setLeaveReason] = useState('');
  const [selectedLeavePeriods, setSelectedLeavePeriods] = useState([]); // array of period_number strings
  const [submittingLeave, setSubmittingLeave] = useState(false);
  const [leaveRequests, setLeaveRequests] = useState([]);
  const [loadingLeaves, setLoadingLeaves] = useState(false);
  const [activeLeaveFilter, setActiveLeaveFilter] = useState(null); // { id, staff_name, start_date, end_date, period_numbers, status }

  const loadLeaveRequests = async () => {
    setLoadingLeaves(true);
    try {
      const data = isStaffOnly ? await leaveApi.getMyLeaves() : await leaveApi.getAllLeaves();
      setLeaveRequests(Array.isArray(data) ? data : []);
    } catch (e) {
      console.error('Failed to load leave requests:', e);
    } finally {
      setLoadingLeaves(false);
    }
  };

  useEffect(() => {
    if (user) loadLeaveRequests();
  }, [user?.id, isStaffOnly]);

  const toggleLeavePeriod = (pNum) => {
    const key = String(pNum);
    setSelectedLeavePeriods(prev =>
      prev.includes(key) ? prev.filter(x => x !== key) : [...prev, key]
    );
  };

  const handleSubmitLeaveRequest = async (e) => {
    e.preventDefault();
    if (!leaveReason.trim()) {
      setError('Please enter a reason for your leave request.');
      return;
    }
    if (leaveMode === 'hours' && teacherSchedule.length > 0 && selectedLeavePeriods.length === 0) {
      setError('Please select at least one period/hour, or switch to "Full Day(s)".');
      return;
    }
    const effectiveEndDate = leaveMode === 'days'
      ? (leaveEndDate >= selectedDate ? leaveEndDate : selectedDate)
      : selectedDate;
    setSubmittingLeave(true);
    setError('');
    setSuccessMsg('');
    try {
      const periodStr = leaveMode === 'hours' && selectedLeavePeriods.length > 0
        ? selectedLeavePeriods.sort((a, b) => Number(a) - Number(b)).join(',')
        : 'All';
      const res = await leaveApi.applyLeave({
        staff_id: ownStaffProfile?.id || (selectedFacultyId ? parseInt(selectedFacultyId) : undefined),
        start_date: selectedDate,
        end_date: effectiveEndDate,
        leave_type: leaveType,
        period_numbers: periodStr,
        reason: leaveReason.trim()
      });
      setSuccessMsg(res.message || 'Leave request submitted to Admin for approval.');
      setLeaveReason('');
      setSelectedLeavePeriods([]);
      await loadLeaveRequests();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to submit leave request.');
    } finally {
      setSubmittingLeave(false);
    }
  };

  const handleReviewLeave = async (leave, newStatus) => {
    setError('');
    setSuccessMsg('');
    try {
      const res = await leaveApi.reviewLeave(leave.id, {
        status: newStatus,
        review_remarks: newStatus === 'Approved' ? 'Approved by Admin' : 'Rejected by Admin'
      });
      setSuccessMsg(res.message || `Leave #${leave.id} ${newStatus.toLowerCase()}.`);
      await loadLeaveRequests();
      if (newStatus === 'Approved') {
        handleLoadLeaveForCoverage({ ...leave, status: 'Approved' });
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to update leave request.');
    }
  };

  const handleLoadLeaveForCoverage = (leave) => {
    setActiveLeaveFilter(leave);
    setSelectedDate(leave.start_date);
    const sid = String(leave.staff_id);
    setSelectedFacultyId(sid);
    fetchTeacherSchedule(sid);
  };

  // Load baseline faculty list (for Staff, lock strictly to logged-in user's staff profile)
  useEffect(() => {
    const loadFaculty = async () => {
      try {
        if (isStaffOnly) {
          if (ownStaffProfile?.id) {
            const ownEntry = [{ id: ownStaffProfile.id, name: ownStaffProfile.name, status: 'Active' }];
            setFacultyList(ownEntry);
            const ownIdStr = String(ownStaffProfile.id);
            setSelectedFacultyId(ownIdStr);
            fetchTeacherSchedule(ownIdStr);
            return;
          }
          // Fallback: match by user_id or email in staff roster
          const staff = await adminApi.getStaff();
          const matched = staff.find(
            s => s.user_id === user?.id || (s.email && user?.email && s.email.toLowerCase() === user.email.toLowerCase())
          );
          if (matched) {
            setFacultyList([matched]);
            const ownIdStr = String(matched.id);
            setSelectedFacultyId(ownIdStr);
            fetchTeacherSchedule(ownIdStr);
          } else {
            setFacultyList([]);
          }
          return;
        }
        const staff = await adminApi.getStaff();
        setFacultyList(staff.filter(s => s.status === 'Active'));
      } catch (e) {
        console.error(e);
        setError('Failed to load faculty roster.');
      }
    };
    loadFaculty();
  }, [isStaffOnly, ownStaffProfile?.id, ownStaffProfile?.name, user?.id, user?.email]);

  // Fetch substitutions log for the selected date
  const loadSubstitutionsLog = async () => {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(selectedDate || '')) {
      setSubstitutionsLog([]);
      return;
    }
    setLoadingLog(true);
    try {
      const logs = await timetableApi.getSubstitutionsByDate(selectedDate);
      setSubstitutionsLog(logs);
    } catch (e) {
      console.error(e);
    } finally {
      setLoadingLog(false);
    }
  };

  useEffect(() => {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(selectedDate || '')) {
      setSubstitutionsLog([]);
      setTeacherSchedule([]);
      return;
    }
    loadSubstitutionsLog();
    if (selectedFacultyId) {
      fetchTeacherSchedule();
    } else {
      setTeacherSchedule([]);
    }
  }, [selectedDate]);

  // Fetch the selected teacher's schedule and substitute candidates
  const fetchTeacherSchedule = async (staffId = selectedFacultyId) => {
    if (!staffId || !/^\d{4}-\d{2}-\d{2}$/.test(selectedDate || '')) return;
    setLoadingSchedule(true);
    setError('');
    try {
      const schedule = await timetableApi.getTeacherScheduleForAbsence(staffId, selectedDate);
      setTeacherSchedule(schedule);
      
      // Clear selected substitutes state
      setSelectedSubstitutes({});
    } catch (e) {
      console.error(e);
      setError('Failed to retrieve teacher schedule details.');
    } finally {
      setLoadingSchedule(false);
    }
  };

  const handleFacultyChange = (e) => {
    const id = e.target.value;
    setSelectedFacultyId(id);
    if (id) {
      fetchTeacherSchedule(id);
    } else {
      setTeacherSchedule([]);
    }
  };

  // Assign a substitute to a period slot
  const handleAssignSubstitute = async (period) => {
    const subId = selectedSubstitutes[period.timetable_detail_id];
    if (!subId) {
      setError('Please select a substitute teacher first.');
      return;
    }
    
    setError('');
    setSuccessMsg('');
    try {
      await timetableApi.createSubstitution({
        date: selectedDate,
        timeslot_id: period.timeslot_id,
        original_staff_id: parseInt(selectedFacultyId),
        substitute_staff_id: parseInt(subId),
        timetable_detail_id: period.timetable_detail_id
      });
      
      setSuccessMsg('Substitute teacher assigned successfully.');
      setTimeout(() => setSuccessMsg(''), 4000);
      
      // Refresh
      fetchTeacherSchedule();
      loadSubstitutionsLog();
    } catch (e) {
      console.error(e);
      setError(e.response?.data?.detail || 'Failed to assign substitute.');
    }
  };

  // Release/Cancel a substitution
  const handleCancelSubstitution = async (subId) => {
    setError('');
    setSuccessMsg('');
    try {
      await timetableApi.deleteSubstitution(subId);
      setSuccessMsg('Substitution record released successfully.');
      setTimeout(() => setSuccessMsg(''), 4000);
      
      // Refresh
      fetchTeacherSchedule();
      loadSubstitutionsLog();
    } catch (e) {
      console.error(e);
      setError('Failed to release substitution.');
    }
  };

  // Auto-Cover All: assign least-loaded candidate to every uncovered slot
  const handleAutoCoverAll = async () => {
    const uncoveredPeriods = teacherSchedule.filter(p => !p.is_substituted && p.candidates.length > 0);
    if (uncoveredPeriods.length === 0) {
      setError('No uncovered slots with available candidates.');
      return;
    }

    setError('');
    setSuccessMsg('');
    let assigned = 0;
    for (const period of uncoveredPeriods) {
      // Pick the candidate with the lowest sub_count (workload-balanced)
      const best = [...period.candidates].sort((a, b) => (a.sub_count || 0) - (b.sub_count || 0))[0];
      if (!best) continue;
      try {
        await timetableApi.createSubstitution({
          date: selectedDate,
          timeslot_id: period.timeslot_id,
          original_staff_id: parseInt(selectedFacultyId),
          substitute_staff_id: best.id,
          timetable_detail_id: period.timetable_detail_id
        });
        assigned++;
      } catch (e) {
        console.error('Auto-assign error for period', period.period_number, e);
      }
    }
    setSuccessMsg(`Auto-covered ${assigned} slot${assigned !== 1 ? 's' : ''} successfully.`);
    setTimeout(() => setSuccessMsg(''), 5000);
    fetchTeacherSchedule();
    loadSubstitutionsLog();
  };

  // Run AI Optimization simulation
  const handleRunAiOptimization = async () => {
    if (!selectedFacultyId) {
      setError('Please select an absent faculty member first.');
      return;
    }
    setAiLoading(true);
    setError('');
    try {
      const data = await timetableApi.aiAutoSubstitute(parseInt(selectedFacultyId), selectedDate, false);
      setAiResult(data);
      setAiModalOpen(true);
    } catch (err) {
      console.error('AI Optimization error:', err);
      setError(err.response?.data?.detail || 'AI Optimization failed to evaluate substitute candidates.');
    } finally {
      setAiLoading(false);
    }
  };

  // 1-Click apply AI matches
  const handleApplyAiMatches = async () => {
    setAiLoading(true);
    try {
      const data = await timetableApi.aiAutoSubstitute(parseInt(selectedFacultyId), selectedDate, true);
      setSuccessMsg(`AI Auto-Assigned ${data.auto_assigned_count || 0} period(s) with workload rebalancing!`);
      setTimeout(() => setSuccessMsg(''), 5000);
      setAiModalOpen(false);
      fetchTeacherSchedule();
      loadSubstitutionsLog();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to apply AI substitutions.');
    } finally {
      setAiLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      
      {/* Status Toasts */}
      {successMsg && (
        <div className="flex items-center gap-2 bg-green-550/15 border border-green-500/30 p-4 rounded-2xl text-green-700 dark:text-green-300 text-xs font-bold animate-fade-in">
          <CheckCircle className="w-4 h-4 text-green-550 shrink-0" />
          {successMsg}
        </div>
      )}
      {error && (
        <div className="flex items-center gap-2 bg-red-500/10 border border-red-500/30 p-4 rounded-2xl text-red-600 dark:text-red-400 text-xs font-bold animate-fade-in">
          <AlertCircle className="w-4 h-4 shrink-0" />
          {error}
        </div>
      )}

      {/* Admin / HOD Leave Approval Queue */}
      {!isStaffOnly && (
        <div className="glass-card p-6 rounded-3xl border border-slate-200 dark:border-slate-800/80 shadow-glass">
          <div className="flex items-center justify-between pb-3 border-b border-slate-200 dark:border-slate-800/80 mb-4">
            <div className="flex items-center gap-2">
              <AlertCircle className="w-4 h-4 text-amber-500" />
              <h3 className="text-sm font-bold text-slate-800 dark:text-white uppercase tracking-wider">
                Staff Leave Requests (Admin Approval)
              </h3>
            </div>
            <span className="text-[10px] font-bold px-2.5 py-0.5 rounded-full bg-amber-500/15 text-amber-600 dark:text-amber-400 border border-amber-500/30">
              {leaveRequests.filter(l => l.status === 'Pending').length} Pending
            </span>
          </div>

          {loadingLeaves ? (
            <div className="text-center py-6 text-xs text-slate-400">Loading leave requests...</div>
          ) : leaveRequests.filter(l => l.status === 'Pending').length === 0 ? (
            <div className="text-center py-6 text-xs text-slate-450 dark:text-slate-500">No pending leave requests.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="border-b border-slate-200 dark:border-slate-800 text-[10px] text-slate-400 font-bold uppercase tracking-wider">
                    <th className="pb-2.5 font-semibold">Faculty</th>
                    <th className="pb-2.5 font-semibold">Date</th>
                    <th className="pb-2.5 font-semibold">Type</th>
                    <th className="pb-2.5 font-semibold">Period(s)</th>
                    <th className="pb-2.5 font-semibold">Reason</th>
                    <th className="pb-2.5 font-semibold">Status</th>
                    <th className="pb-2.5 font-semibold text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800/40">
                  {leaveRequests.filter(l => l.status === 'Pending').map(lv => (
                    <tr key={lv.id} className="text-slate-700 dark:text-slate-300">
                      <td className="py-2.5 font-bold">{lv.staff_name}</td>
                      <td className="py-2.5">
                        {lv.start_date === lv.end_date
                          ? formatDMY(lv.start_date)
                          : `${formatDMY(lv.start_date)} → ${formatDMY(lv.end_date)}`}
                      </td>
                      <td className="py-2.5">
                        <span className="px-2 py-0.5 rounded-md bg-indigo-500/10 text-indigo-600 dark:text-indigo-400 font-bold text-[10px]">
                          {lv.leave_type}
                        </span>
                      </td>
                      <td className="py-2.5 font-semibold">
                        {lv.period_numbers && lv.period_numbers !== 'All'
                          ? lv.period_numbers.split(',').map(p => `Hour ${Number(p) < 4 ? p : Number(p) - 1}`).join(', ')
                          : 'All Periods'}
                      </td>
                      <td className="py-2.5 max-w-[200px] truncate" title={lv.reason}>{lv.reason}</td>
                      <td className="py-2.5">
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                          lv.status === 'Approved'
                            ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400'
                            : lv.status === 'Rejected'
                            ? 'bg-red-500/15 text-red-600 dark:text-red-400'
                            : 'bg-amber-500/15 text-amber-600 dark:text-amber-400'
                        }`}>
                          {lv.status}
                        </span>
                      </td>
                      <td className="py-2.5 text-right space-x-1.5 whitespace-nowrap">
                        {lv.status === 'Pending' && (
                          <>
                            <button
                              onClick={() => handleReviewLeave(lv, 'Approved')}
                              className="px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-[10px] font-bold cursor-pointer"
                            >
                              Approve
                            </button>
                            <button
                              onClick={() => handleReviewLeave(lv, 'Rejected')}
                              className="px-2.5 py-1 rounded-lg bg-red-500/15 hover:bg-red-500/25 text-red-600 dark:text-red-400 text-[10px] font-bold cursor-pointer"
                            >
                              Reject
                            </button>
                          </>
                        )}
                        <button
                          onClick={() => handleLoadLeaveForCoverage(lv)}
                          className="px-2.5 py-1 rounded-lg bg-brand-500/15 hover:bg-brand-500/25 text-brand-600 dark:text-brand-400 text-[10px] font-bold cursor-pointer"
                        >
                          Manage Cover
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Control Panel Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        
        {/* Left Side: Controls */}
        <div className="glass-card p-6 rounded-3xl border border-slate-200 dark:border-slate-800/80 shadow-glass flex flex-col gap-4 self-start">
          <div className="flex items-center gap-2 pb-2 border-b border-slate-200 dark:border-slate-800/80">
            <UserCheck className="w-4 h-4 text-brand-500" />
            <h3 className="text-sm font-bold text-slate-800 dark:text-white uppercase tracking-wider">Absence Reporter</h3>
          </div>

          {/* Date Selector */}
          <div>
            <div className="flex items-center justify-between mb-1.5">
              <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">
                {isStaffOnly ? (leaveMode === 'days' ? 'From Date' : 'Leave Date') : 'Absence Date'}
              </label>
              <span className="text-[10px] font-bold text-slate-500 dark:text-slate-400">{formatDMY(selectedDate)}</span>
            </div>
            <div className="relative">
              <Calendar className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
              <input
                type="date"
                value={selectedDate}
                onChange={(e) => setSelectedDate(e.target.value)}
                className="w-full pl-10 pr-3 py-2 text-xs bg-slate-100/50 dark:bg-slate-950 border border-slate-200 dark:border-slate-850 rounded-xl focus:outline-none focus:ring-1 focus:ring-brand-500 dark:text-white"
              />
            </div>
          </div>

          {/* Teacher Selector (locked to logged-in Staff, dropdown for Admin/HOD) */}
          <div>
            <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1.5">
              {isStaffOnly ? 'Logged-in Faculty Member' : 'Absent Faculty Member'}
            </label>
            {isStaffOnly ? (
              <div className="w-full px-3 py-2 text-xs font-bold bg-slate-100/80 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl text-slate-800 dark:text-white">
                {ownStaffProfile?.name || facultyList[0]?.name || user?.email}
              </div>
            ) : (
              <select
                value={selectedFacultyId}
                onChange={handleFacultyChange}
                className="w-full px-3 py-2 text-xs bg-slate-100/50 dark:bg-slate-950 border border-slate-200 dark:border-slate-850 rounded-xl focus:outline-none focus:ring-1 focus:ring-brand-500 dark:text-white cursor-pointer"
              >
                <option value="">-- Choose Instructor --</option>
                {facultyList.map(fac => (
                  <option key={fac.id} value={fac.id}>{fac.name}</option>
                ))}
              </select>
            )}
          </div>

          {isStaffOnly ? (
            <form onSubmit={handleSubmitLeaveRequest} className="space-y-3 pt-1">
              {/* Duration Mode: Specific Hour(s) vs Full Day(s) */}
              <div>
                <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1.5">Leave Duration</label>
                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    onClick={() => setLeaveMode('hours')}
                    className={`py-2 px-2.5 rounded-xl text-[11px] font-bold border transition-all cursor-pointer ${
                      leaveMode === 'hours'
                        ? 'bg-brand-600 text-white border-brand-600 shadow-sm'
                        : 'bg-slate-100/60 dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-800'
                    }`}
                  >
                    Specific Hour(s)
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setLeaveMode('days');
                      if (leaveEndDate < selectedDate) setLeaveEndDate(selectedDate);
                    }}
                    className={`py-2 px-2.5 rounded-xl text-[11px] font-bold border transition-all cursor-pointer ${
                      leaveMode === 'days'
                        ? 'bg-brand-600 text-white border-brand-600 shadow-sm'
                        : 'bg-slate-100/60 dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-800'
                    }`}
                  >
                    Full Day(s)
                  </button>
                </div>
              </div>

              {leaveMode === 'days' && (
                <div>
                  <div className="flex items-center justify-between mb-1">
                    <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">To Date</label>
                    <span className="text-[10px] font-bold text-indigo-600 dark:text-indigo-400">
                      {formatDMY(leaveEndDate >= selectedDate ? leaveEndDate : selectedDate)} · {Math.max(1, Math.round((new Date((leaveEndDate >= selectedDate ? leaveEndDate : selectedDate) + 'T00:00:00') - new Date(selectedDate + 'T00:00:00')) / 86400000) + 1)} Day(s)
                    </span>
                  </div>
                  <input
                    type="date"
                    min={selectedDate}
                    value={leaveEndDate >= selectedDate ? leaveEndDate : selectedDate}
                    onChange={(e) => setLeaveEndDate(e.target.value)}
                    className="w-full px-3 py-2 text-xs bg-slate-100/50 dark:bg-slate-950 border border-slate-200 dark:border-slate-850 rounded-xl focus:outline-none focus:ring-1 focus:ring-brand-500 dark:text-white"
                  />
                </div>
              )}

              <div>
                <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">Leave Type</label>
                <select
                  value={leaveType}
                  onChange={(e) => setLeaveType(e.target.value)}
                  className="w-full px-3 py-2 text-xs bg-slate-100/50 dark:bg-slate-950 border border-slate-200 dark:border-slate-850 rounded-xl focus:outline-none focus:ring-1 focus:ring-brand-500 dark:text-white"
                >
                  <option value="Medical">Medical Leave</option>
                  <option value="Casual">Casual Leave</option>
                  <option value="OnDuty">On Duty (OD)</option>
                  <option value="Academic">Academic Leave</option>
                </select>
              </div>

              {leaveMode === 'hours' && (
                <div>
                  <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1.5">
                    Select Period(s) to Request Leave
                  </label>
                  {teacherSchedule.length > 0 ? (
                    <div className="space-y-1.5">
                      {teacherSchedule.map(p => {
                        const hr = p.period_number < 4 ? p.period_number : p.period_number - 1;
                        const checked = selectedLeavePeriods.includes(String(p.period_number));
                        return (
                          <label
                            key={p.timetable_detail_id}
                            className={`flex items-center gap-2 p-2 rounded-xl border text-[11px] cursor-pointer transition-all ${
                              checked
                                ? 'bg-brand-500/10 border-brand-500/40 text-brand-700 dark:text-brand-300 font-bold'
                                : 'bg-slate-50 dark:bg-slate-900/40 border-slate-200 dark:border-slate-800 text-slate-700 dark:text-slate-300'
                            }`}
                          >
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={() => toggleLeavePeriod(p.period_number)}
                              className="accent-brand-600"
                            />
                            <span>Hour {hr} ({p.time_range}) · {p.subject_code || p.subject_name}</span>
                          </label>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="text-[11px] text-slate-400 italic">No periods scheduled on this date.</div>
                  )}
                </div>
              )}

              <div>
                <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">Reason</label>
                <textarea
                  rows={2}
                  required
                  placeholder="e.g., Sudden medical emergency, fever..."
                  value={leaveReason}
                  onChange={(e) => setLeaveReason(e.target.value)}
                  className="w-full px-3 py-2 text-xs bg-slate-100/50 dark:bg-slate-950 border border-slate-200 dark:border-slate-850 rounded-xl focus:outline-none focus:ring-1 focus:ring-brand-500 dark:text-white"
                />
              </div>

              <button
                type="submit"
                disabled={submittingLeave}
                className="w-full py-2.5 rounded-xl bg-brand-600 hover:bg-brand-500 text-white text-xs font-bold shadow-md cursor-pointer disabled:opacity-50"
              >
                {submittingLeave ? 'Submitting Request...' : 'Submit Leave Request to Admin'}
              </button>
            </form>
          ) : selectedFacultyId && (
            <div className="p-3 rounded-xl bg-slate-100/30 dark:bg-slate-900/30 border border-slate-200/50 dark:border-slate-800/40 text-[10px] text-slate-450 dark:text-slate-500 leading-relaxed">
              <span className="font-bold text-slate-700 dark:text-slate-350 block mb-0.5">Absence Policy</span>
              Marking an instructor absent loads their timetabled lectures for the date. You can assign coverage classes slot-by-slot from available recommended substitute candidates.
            </div>
          )}
        </div>

        {/* Right Side: Schedule & Candidates */}
        <div className="lg:col-span-2 glass-card p-6 rounded-3xl border border-slate-200 dark:border-slate-800/80 shadow-glass flex flex-col min-h-[300px]">
          <div className="flex items-center justify-between pb-3 border-b border-slate-200 dark:border-slate-800/80 mb-5">
            <div className="flex items-center gap-2">
              <Clock className="w-4 h-4 text-brand-500" />
              <h3 className="text-sm font-bold text-slate-800 dark:text-white uppercase tracking-wider">Affected Periods schedule</h3>
            </div>
            {selectedFacultyId && (
              <span className="text-[10px] bg-red-500/10 text-red-650 dark:text-red-300 font-bold border border-red-500/20 px-2 py-0.5 rounded-full animate-pulse uppercase tracking-wider">
                Marked Absent
              </span>
            )}
          </div>

          {loadingSchedule ? (
            <div className="flex-1 flex justify-center items-center">
              <div className="animate-spin rounded-full h-8 w-8 border-3 border-brand-500/20 border-t-brand-500" />
            </div>
          ) : !selectedFacultyId ? (
            <div className="flex-1 flex flex-col justify-center items-center text-center p-8 space-y-2 text-slate-400">
              <Users className="w-10 h-10 text-slate-300 dark:text-slate-750" />
              <p className="text-xs font-bold">No instructor selected</p>
              <p className="text-[10px] text-slate-450 max-w-xs">Select an absent instructor on the left panel to review their teaching details and schedule substitute coverages.</p>
            </div>
          ) : teacherSchedule.length === 0 ? (
            <div className="flex-1 flex flex-col justify-center items-center text-center p-8 space-y-2 text-slate-400">
              <CheckCircle className="w-10 h-10 text-green-500" />
              <p className="text-xs font-bold text-slate-700 dark:text-slate-300">No Lectures Scheduled Today</p>
              <p className="text-[10px] text-slate-450">This instructor has a free schedule on this day of the week.</p>
            </div>
          ) : (
            <div className="space-y-4">
              {/* AI & Quick Coverage Buttons (Admin/HOD only) */}
              {!isStaffOnly && (
                <div className="flex items-center justify-end gap-2 flex-wrap">
                  <button
                    onClick={handleRunAiOptimization}
                    disabled={aiLoading}
                    className="flex items-center gap-1.5 px-4 py-2 bg-gradient-to-r from-purple-600 via-brand-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white rounded-xl text-[10px] font-black tracking-wide uppercase shadow-lg shadow-brand-500/25 cursor-pointer active:scale-95 transition-all"
                  >
                    <Cpu className={`w-3.5 h-3.5 ${aiLoading ? 'animate-spin' : 'text-amber-300'}`} />
                    {aiLoading ? 'Optimizing AI Weights...' : 'AI Smart Auto-Match & Rebalance'}
                  </button>

                  {teacherSchedule.some(p => !p.is_substituted && p.candidates.length > 0) && (
                    <button
                      onClick={handleAutoCoverAll}
                      className="flex items-center gap-1.5 px-3 py-2 bg-slate-200 dark:bg-slate-800 text-slate-700 dark:text-slate-300 rounded-xl text-[10px] font-bold hover:bg-slate-300 dark:hover:bg-slate-700 cursor-pointer active:scale-95 transition-all"
                    >
                      <Zap className="w-3.5 h-3.5 text-amber-500" />
                      Quick Auto-Cover
                    </button>
                  )}
                </div>
              )}
              {!isStaffOnly && activeLeaveFilter && (
                <div className="flex items-center justify-between gap-2 p-3 rounded-2xl bg-indigo-500/10 border border-indigo-500/25 text-xs">
                  <div className="text-indigo-700 dark:text-indigo-300 font-semibold">
                    Showing requested {activeLeaveFilter.period_numbers && activeLeaveFilter.period_numbers !== 'All'
                      ? `Period(s): ${activeLeaveFilter.period_numbers.split(',').map(p => `Hour ${Number(p) < 4 ? p : Number(p) - 1}`).join(', ')}`
                      : 'All Periods'} for <strong>{activeLeaveFilter.staff_name}</strong> ({activeLeaveFilter.start_date === activeLeaveFilter.end_date ? formatDMY(activeLeaveFilter.start_date) : `${formatDMY(activeLeaveFilter.start_date)} → ${formatDMY(activeLeaveFilter.end_date)}`})
                  </div>
                  <button
                    type="button"
                    onClick={() => setActiveLeaveFilter(null)}
                    className="px-2.5 py-1 rounded-lg bg-white dark:bg-slate-900 border border-indigo-500/30 text-indigo-600 dark:text-indigo-400 text-[10px] font-bold cursor-pointer shrink-0"
                  >
                    Show All Periods
                  </button>
                </div>
              )}
              {(activeLeaveFilter && activeLeaveFilter.period_numbers && activeLeaveFilter.period_numbers !== 'All'
                ? teacherSchedule.filter(p => activeLeaveFilter.period_numbers.split(',').includes(String(p.period_number)))
                : teacherSchedule
              ).map(period => (
                <div
                  key={period.timetable_detail_id}
                  className={`border rounded-2xl p-4 flex flex-col md:flex-row md:items-center justify-between gap-4 transition-all ${
                    period.is_substituted
                      ? 'bg-green-500/5 border-green-550/20'
                      : 'bg-slate-100/30 dark:bg-slate-900/10 border-slate-200 dark:border-slate-850'
                  }`}
                >
                  {/* Left: Session details */}
                  <div className="flex items-start gap-3">
                    <div className="w-8 h-8 rounded-full bg-brand-500/10 border border-brand-500/20 text-brand-500 font-black text-xs flex items-center justify-center shrink-0">
                      H{period.period_number}
                    </div>
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-bold text-slate-800 dark:text-white">{period.subject_name}</span>
                        <span className="text-[9px] font-bold text-slate-400 font-mono bg-slate-200/50 dark:bg-slate-800 px-1 py-0.2 rounded">{period.subject_code}</span>
                      </div>
                      <div className="flex flex-wrap gap-x-3 text-[10px] text-slate-500 dark:text-slate-400 mt-1">
                        <span>Sec: <span className="font-bold text-slate-750 dark:text-slate-300">{period.section_name}</span></span>
                        <span>•</span>
                        <span className="flex items-center gap-0.5"><MapPin className="w-3 h-3 text-slate-400" />{period.room_number}</span>
                        <span>•</span>
                        <span>Time: {period.time_range}</span>
                      </div>
                    </div>
                  </div>

                  {/* Right: Actions / Sub candidates dropdown */}
                  <div className="flex items-center gap-2 shrink-0 md:justify-end">
                    {period.is_substituted ? (
                      <div className="flex items-center gap-3">
                        <div className="text-right">
                          <span className="text-[9px] font-extrabold text-green-500 bg-green-500/10 border border-green-500/20 px-1.5 py-0.5 rounded uppercase block w-max ml-auto">COVERED</span>
                          <span className="text-[10px] font-bold text-slate-700 dark:text-slate-350 mt-1 block">Cover: {period.substitute_staff_name}</span>
                        </div>
                        {!isStaffOnly && (
                          <button
                            onClick={() => handleCancelSubstitution(period.substitution_id)}
                            className="p-2 text-red-500 hover:bg-red-500/10 rounded-xl border border-red-500/10 hover:border-red-500/35 transition-all cursor-pointer"
                            title="Release Substitution Cover"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        )}
                      </div>
                    ) : isStaffOnly ? (
                      <div className="text-right text-[10px] text-slate-500 dark:text-slate-400">
                        <span className="font-bold text-indigo-600 dark:text-indigo-400 block">
                          {period.candidates.length > 0
                            ? `${period.candidates.length} Suitable Substitute(s): ${period.candidates.slice(0, 2).map(c => c.name).join(', ')}`
                            : 'Awaiting Admin Coverage'}
                        </span>
                        <span className="text-[9px]">Admin approves &amp; assigns cover</span>
                      </div>
                    ) : (
                      <div className="flex items-center gap-2 w-full md:w-auto">
                        {period.candidates.length > 0 ? (
                          <>
                            <select
                              value={selectedSubstitutes[period.timetable_detail_id] || ''}
                              onChange={(e) => setSelectedSubstitutes(prev => ({
                                ...prev,
                                [period.timetable_detail_id]: e.target.value
                              }))}
                              className="px-2.5 py-1.5 text-[10.5px] bg-white dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-xl focus:outline-none focus:ring-1 focus:ring-brand-500 cursor-pointer max-w-[200px]"
                            >
                              <option value="">-- Available Substitute --</option>
                              {period.candidates.map(cand => (
                                <option key={cand.id} value={cand.id}>
                                  {cand.name} (Covers: {cand.sub_count || 0})
                                </option>
                              ))}
                            </select>
                            <button
                              onClick={() => handleAssignSubstitute(period)}
                              className="px-3 py-1.5 bg-brand-600 hover:bg-brand-500 text-white rounded-xl text-[10px] font-bold shadow-md hover:shadow-brand-500/15 cursor-pointer active:scale-95 transition-all whitespace-nowrap"
                            >
                              Assign Cover
                            </button>
                          </>
                        ) : (
                          <div className="flex items-center gap-1 bg-amber-500/10 border border-amber-500/15 px-2.5 py-1 rounded-xl text-amber-600 dark:text-amber-400 text-[10px] font-semibold">
                            <AlertTriangle className="w-3.5 h-3.5" />
                            No Available Substitute (Conflict / Competency)
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Staff Leave Request Status History */}
      {isStaffOnly && (
        <div className="glass-card p-6 rounded-3xl border border-slate-200 dark:border-slate-800/80 shadow-glass">
          <div className="flex items-center justify-between pb-3 border-b border-slate-200 dark:border-slate-800/80 mb-4">
            <div className="flex items-center gap-2">
              <Clock className="w-4 h-4 text-brand-500" />
              <h3 className="text-sm font-bold text-slate-800 dark:text-white uppercase tracking-wider">My Leave Requests</h3>
            </div>
          </div>
          {loadingLeaves ? (
            <div className="text-center py-6 text-xs text-slate-400">Loading your leave requests...</div>
          ) : leaveRequests.length === 0 ? (
            <div className="text-center py-6 text-xs text-slate-450 dark:text-slate-500">No leave requests submitted yet.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="border-b border-slate-200 dark:border-slate-800 text-[10px] text-slate-400 font-bold uppercase tracking-wider">
                    <th className="pb-2.5 font-semibold">Date</th>
                    <th className="pb-2.5 font-semibold">Type</th>
                    <th className="pb-2.5 font-semibold">Period(s)</th>
                    <th className="pb-2.5 font-semibold">Reason</th>
                    <th className="pb-2.5 font-semibold">Status</th>
                    <th className="pb-2.5 font-semibold">Admin Remarks</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800/40">
                  {leaveRequests.map(lv => (
                    <tr key={lv.id} className="text-slate-700 dark:text-slate-300">
                      <td className="py-2.5 font-semibold">
                        {lv.start_date === lv.end_date
                          ? formatDMY(lv.start_date)
                          : `${formatDMY(lv.start_date)} → ${formatDMY(lv.end_date)} (${Math.max(1, Math.round((new Date(lv.end_date + 'T00:00:00') - new Date(lv.start_date + 'T00:00:00')) / 86400000) + 1)}d)`}
                      </td>
                      <td className="py-2.5">{lv.leave_type}</td>
                      <td className="py-2.5">
                        {lv.period_numbers && lv.period_numbers !== 'All'
                          ? lv.period_numbers.split(',').map(p => `Hour ${Number(p) < 4 ? p : Number(p) - 1}`).join(', ')
                          : 'All Periods'}
                      </td>
                      <td className="py-2.5">{lv.reason}</td>
                      <td className="py-2.5">
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                          lv.status === 'Approved'
                            ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400'
                            : lv.status === 'Rejected'
                            ? 'bg-red-500/15 text-red-600 dark:text-red-400'
                            : 'bg-amber-500/15 text-amber-600 dark:text-amber-400'
                        }`}>
                          {lv.status}
                        </span>
                      </td>
                      <td className="py-2.5 text-slate-500">{lv.review_remarks || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Active Substitution Log (Selected Date) */}
      <div className="glass-card p-6 rounded-3xl border border-slate-250 dark:border-slate-800/60 shadow-glass">
        <div className="flex items-center gap-2 pb-3 border-b border-slate-200 dark:border-slate-800/80 mb-5">
          <BookOpen className="w-4 h-4 text-brand-500" />
          <h3 className="text-sm font-bold text-slate-800 dark:text-white uppercase tracking-wider">Substitution Coverage Log</h3>
          <span className="ml-auto text-[10px] font-bold text-slate-400 bg-slate-100 dark:bg-slate-800/60 px-2 py-0.5 rounded border border-slate-200/50 dark:border-slate-700">
            Date: {formatDMY(selectedDate)}
          </span>
        </div>

        {loadingLog ? (
          <div className="flex justify-center items-center py-10">
            <div className="animate-spin rounded-full h-6 w-6 border-2 border-brand-500/20 border-t-brand-500" />
          </div>
        ) : substitutionsLog.length === 0 ? (
          <div className="text-center py-8 text-slate-450 dark:text-slate-500 text-xs">No active substitutions logged for this date.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-[10px] text-slate-400 font-bold uppercase tracking-wider">
                  <th className="pb-3 font-semibold">Class Section</th>
                  <th className="pb-3 font-semibold">Subject / Code</th>
                  <th className="pb-3 font-semibold">Room</th>
                  <th className="pb-3 font-semibold">Absent Instructor</th>
                  <th className="pb-3 font-semibold">Substitute Cover</th>
                  <th className="pb-3 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/40">
                {(isStaffOnly && ownStaffProfile?.id
                  ? substitutionsLog.filter(log => log.original_staff_id === ownStaffProfile.id || log.substitute_staff_id === ownStaffProfile.id)
                  : substitutionsLog
                ).map(log => (
                  <tr key={log.id} className="text-slate-700 dark:text-slate-350 hover:bg-slate-50/50 dark:hover:bg-slate-800/5">
                    <td className="py-3 font-semibold">{log.section_name}</td>
                    <td className="py-3">
                      <span className="font-semibold">{log.subject_name}</span>
                      <span className="ml-1 text-[9px] font-bold text-slate-400 font-mono bg-slate-100 dark:bg-slate-800/55 px-1 py-0.1 rounded">{log.subject_code}</span>
                    </td>
                    <td className="py-3 font-semibold">{log.room_number}</td>
                    <td className="py-3 text-red-500 font-medium">{log.original_staff_name}</td>
                    <td className="py-3 text-green-600 dark:text-green-400 font-bold">{log.substitute_staff_name}</td>
                    <td className="py-3 text-right">
                      {!isStaffOnly ? (
                        <button
                          onClick={() => handleCancelSubstitution(log.id)}
                          className="px-2 py-1 bg-red-500/10 hover:bg-red-500/15 border border-red-550/15 text-red-650 dark:text-red-400 rounded-lg text-[10px] font-bold transition-all cursor-pointer"
                        >
                          Release
                        </button>
                      ) : (
                        <span className="text-[10px] text-slate-400 font-semibold">Approved</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Processed Leave Requests (Approved on Left, Rejected on Right) */}
      {!isStaffOnly && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Approved Leaves */}
          <div className="glass-card p-6 rounded-3xl border border-emerald-500/20 shadow-glass">
            <div className="flex items-center justify-between pb-3 border-b border-slate-200 dark:border-slate-800/80 mb-4">
              <div className="flex items-center gap-2">
                <CheckCircle className="w-4 h-4 text-emerald-500" />
                <h3 className="text-sm font-bold text-slate-800 dark:text-white uppercase tracking-wider">
                  Approved Leaves
                </h3>
              </div>
              <span className="text-[10px] font-bold px-2.5 py-0.5 rounded-full bg-emerald-500/15 text-emerald-600 dark:text-emerald-400">
                {leaveRequests.filter(l => l.status === 'Approved').length}
              </span>
            </div>
            {leaveRequests.filter(l => l.status === 'Approved').length === 0 ? (
              <div className="text-center py-6 text-xs text-slate-450 dark:text-slate-500">No approved leave requests yet.</div>
            ) : (
              <div className="space-y-2.5 max-h-80 overflow-y-auto pr-1">
                {leaveRequests.filter(l => l.status === 'Approved').map(lv => (
                  <div key={lv.id} className="p-3 rounded-2xl bg-emerald-500/5 border border-emerald-500/20 flex items-center justify-between gap-3 text-xs">
                    <div className="min-w-0">
                      <div className="font-bold text-slate-800 dark:text-white truncate">{lv.staff_name}</div>
                      <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">
                        {lv.start_date === lv.end_date ? formatDMY(lv.start_date) : `${formatDMY(lv.start_date)} → ${formatDMY(lv.end_date)}`}
                        {' · '}
                        <span className="font-semibold text-indigo-600 dark:text-indigo-400">{lv.leave_type}</span>
                        {' · '}
                        <span className="font-semibold">
                          {lv.period_numbers && lv.period_numbers !== 'All'
                            ? lv.period_numbers.split(',').map(p => `Hour ${Number(p) < 4 ? p : Number(p) - 1}`).join(', ')
                            : 'All Periods'}
                        </span>
                      </div>
                      <div className="text-[10px] text-slate-500 truncate mt-0.5" title={lv.reason}>{lv.reason}</div>
                    </div>
                    <button
                      onClick={() => handleLoadLeaveForCoverage(lv)}
                      className="px-2.5 py-1.5 rounded-xl bg-brand-500/15 hover:bg-brand-500/25 text-brand-600 dark:text-brand-400 text-[10px] font-bold cursor-pointer shrink-0"
                    >
                      Manage Cover
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Rejected Leaves */}
          <div className="glass-card p-6 rounded-3xl border border-red-500/20 shadow-glass">
            <div className="flex items-center justify-between pb-3 border-b border-slate-200 dark:border-slate-800/80 mb-4">
              <div className="flex items-center gap-2">
                <X className="w-4 h-4 text-red-500" />
                <h3 className="text-sm font-bold text-slate-800 dark:text-white uppercase tracking-wider">
                  Rejected Leaves
                </h3>
              </div>
              <span className="text-[10px] font-bold px-2.5 py-0.5 rounded-full bg-red-500/15 text-red-600 dark:text-red-400">
                {leaveRequests.filter(l => l.status === 'Rejected').length}
              </span>
            </div>
            {leaveRequests.filter(l => l.status === 'Rejected').length === 0 ? (
              <div className="text-center py-6 text-xs text-slate-450 dark:text-slate-500">No rejected leave requests.</div>
            ) : (
              <div className="space-y-2.5 max-h-80 overflow-y-auto pr-1">
                {leaveRequests.filter(l => l.status === 'Rejected').map(lv => (
                  <div key={lv.id} className="p-3 rounded-2xl bg-red-500/5 border border-red-500/20 flex items-center justify-between gap-3 text-xs">
                    <div className="min-w-0">
                      <div className="font-bold text-slate-800 dark:text-white truncate">{lv.staff_name}</div>
                      <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">
                        {lv.start_date === lv.end_date ? formatDMY(lv.start_date) : `${formatDMY(lv.start_date)} → ${formatDMY(lv.end_date)}`}
                        {' · '}
                        <span className="font-semibold text-indigo-600 dark:text-indigo-400">{lv.leave_type}</span>
                        {' · '}
                        <span className="font-semibold">
                          {lv.period_numbers && lv.period_numbers !== 'All'
                            ? lv.period_numbers.split(',').map(p => `Hour ${Number(p) < 4 ? p : Number(p) - 1}`).join(', ')
                            : 'All Periods'}
                        </span>
                      </div>
                      <div className="text-[10px] text-slate-500 truncate mt-0.5" title={lv.reason}>{lv.reason}</div>
                    </div>
                    <span className="px-2 py-0.5 rounded-full bg-red-500/15 text-red-600 dark:text-red-400 text-[10px] font-bold uppercase shrink-0">
                      Rejected
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* AI Smart Substitution Optimization Modal */}
      {aiModalOpen && aiResult && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/75 backdrop-blur-md animate-fade-in">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-3xl max-w-2xl w-full p-6 shadow-2xl space-y-5 max-h-[90vh] flex flex-col">
            {/* Modal Header */}
            <div className="flex items-center justify-between border-b border-slate-200 dark:border-slate-800 pb-3">
              <div className="flex items-center gap-3">
                <div className="p-2.5 bg-gradient-to-br from-brand-600 to-indigo-600 rounded-2xl text-white shadow-md shadow-brand-500/20">
                  <Cpu className="w-5 h-5 animate-pulse" />
                </div>
                <div>
                  <h3 className="text-base font-extrabold text-slate-900 dark:text-white flex items-center gap-2">
                    AI Smart Substitution Engine
                    <span className="text-[10px] px-2 py-0.5 rounded-full bg-brand-500/10 text-brand-600 dark:text-brand-400 font-mono font-bold border border-brand-500/20">
                      Multi-Constraint V2.4
                    </span>
                  </h3>
                  <p className="text-xs text-slate-400">
                    Target: <span className="font-bold text-slate-700 dark:text-slate-300">{aiResult.absent_faculty_name}</span> | Date: <span className="font-mono text-slate-700 dark:text-slate-300">{selectedDate}</span>
                  </p>
                </div>
              </div>
              <button
                onClick={() => setAiModalOpen(false)}
                className="p-1.5 rounded-xl hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-400 hover:text-slate-600 dark:hover:text-slate-200"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* AI Optimization Criteria Banner */}
            <div className="p-3.5 rounded-2xl bg-gradient-to-r from-brand-500/10 via-purple-500/10 to-indigo-500/10 border border-brand-500/20 text-xs space-y-1.5">
              <div className="font-bold text-brand-600 dark:text-brand-300 flex items-center gap-1.5 text-xs">
                <Zap className="w-3.5 h-3.5 text-amber-400" />
                Algorithmic Objective Breakdown:
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[10px]">
                <div className="p-2 rounded-xl bg-white/60 dark:bg-slate-950/40 border border-brand-500/15">
                  <span className="text-slate-400 block">Subject Fit</span>
                  <span className="font-bold text-slate-900 dark:text-white">+40 pts (Specialist)</span>
                </div>
                <div className="p-2 rounded-xl bg-white/60 dark:bg-slate-950/40 border border-brand-500/15">
                  <span className="text-slate-400 block">Workload Balance</span>
                  <span className="font-bold text-slate-900 dark:text-white">+35 pts (Min Loads)</span>
                </div>
                <div className="p-2 rounded-xl bg-white/60 dark:bg-slate-950/40 border border-brand-500/15">
                  <span className="text-slate-400 block">Department Align</span>
                  <span className="font-bold text-slate-900 dark:text-white">+15 pts (Same Dept)</span>
                </div>
                <div className="p-2 rounded-xl bg-white/60 dark:bg-slate-950/40 border border-brand-500/15">
                  <span className="text-slate-400 block">Conflict Shield</span>
                  <span className="font-bold text-emerald-500">100% Slot Safe</span>
                </div>
              </div>
            </div>

            {/* Recommendations List */}
            <div className="flex-1 overflow-y-auto space-y-3 pr-1">
              {aiResult.recommendations && aiResult.recommendations.length > 0 ? (
                aiResult.recommendations.map((rec, idx) => (
                  <div
                    key={idx}
                    className="p-3.5 rounded-2xl bg-slate-50 dark:bg-slate-950/60 border border-slate-200/80 dark:border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs"
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-black text-brand-600 dark:text-brand-400 font-mono">
                          Period {rec.period_number}
                        </span>
                        <span className="font-bold text-slate-900 dark:text-white">
                          {rec.subject_name}
                        </span>
                        <span className="text-[10px] text-slate-400 font-mono">({rec.section_name})</span>
                      </div>
                      <div className="text-[10px] text-slate-500 mt-0.5">
                        Room: {rec.room_number || 'Designated Class'}
                      </div>
                    </div>

                    {rec.selected_candidate ? (
                      <div className="flex items-center gap-3">
                        <div className="text-right">
                          <div className="font-bold text-slate-800 dark:text-slate-200 flex items-center justify-end gap-1">
                            <Award className="w-3.5 h-3.5 text-amber-400" />
                            {rec.selected_candidate.name}
                          </div>
                          <div className="text-[10px] text-slate-400 flex items-center justify-end gap-1.5 mt-0.5">
                            <span className="px-1.5 py-0.2 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 rounded font-bold font-mono">
                              {rec.selected_candidate.score}% Match
                            </span>
                            <span>{rec.selected_candidate.reason}</span>
                          </div>
                        </div>
                      </div>
                    ) : (
                      <span className="text-[10px] font-bold text-red-400 bg-red-500/10 px-2 py-1 rounded-lg">
                        No free faculty candidate
                      </span>
                    )}
                  </div>
                ))
              ) : (
                <div className="py-8 text-center text-xs text-slate-400">
                  No affected periods for this instructor today.
                </div>
              )}
            </div>

            {/* Modal Actions */}
            <div className="flex items-center justify-between border-t border-slate-200 dark:border-slate-800 pt-3">
              <div className="text-xs text-slate-400">
                Coverage: <span className="font-bold text-emerald-500">{aiResult.coverage_rate || '100%'}</span>
              </div>
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={() => setAiModalOpen(false)}
                  className="px-4 py-2 rounded-xl border border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-300 text-xs font-bold hover:bg-slate-100 dark:hover:bg-slate-800 transition-all"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={handleApplyAiMatches}
                  disabled={aiLoading || !aiResult.recommendations?.some(r => r.selected_candidate)}
                  className="px-5 py-2.5 rounded-xl bg-gradient-to-r from-brand-600 to-indigo-600 hover:from-brand-500 hover:to-indigo-500 text-white text-xs font-black tracking-wide uppercase transition-all shadow-md hover:shadow-brand-500/25 flex items-center gap-2 cursor-pointer disabled:opacity-50"
                >
                  <Check className="w-4 h-4 text-emerald-300" />
                  {aiLoading ? 'Auto-Assigning...' : '1-Click Auto-Assign All Matches'}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default SubstitutionManager;
