import React, { useState, useEffect } from 'react';
import { adminApi, timetableApi, versionApi } from '../services/api';
import TimetableGrid from '../components/TimetableGrid';
import {
  Zap,
  Activity,
  Save,
  HelpCircle,
  AlertTriangle,
  CheckCircle,
  History,
  Wrench,
  RotateCcw,
  FileSearch,
  Layers,
  X,
  Send,
  CheckCircle2,
  AlertCircle,
  Edit3,
  Pencil,
  Check,
  Calendar
} from 'lucide-react';
import { renderGroupedSectionOptions, categorizeSection } from '../utils/sectionGrouping';

const TimetableEditor = () => {
  const [sections, setSections] = useState([]);
  const [selectedSectionId, setSelectedSectionId] = useState('');
  const [selectedDeptFilter, setSelectedDeptFilter] = useState('ALL'); // 'ALL' | 'CA' | 'CS'
  const [academicYear, setAcademicYear] = useState('');
  const [academicYears, setAcademicYears] = useState([]);
  const [semester, setSemester] = useState(1);

  // Loaded Timetable details
  const [timetable, setTimetable] = useState(null);
  const [timeslots, setTimeslots] = useState([]);
  const [staffList, setStaffList] = useState([]);
  const [subjectsList, setSubjectsList] = useState([]);
  const [classroomsList, setClassroomsList] = useState([]);

  // States
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [generationLog, setGenerationLog] = useState('');
  const [generationMetrics, setGenerationMetrics] = useState(null);

  // Manual Override States
  const [draftDetails, setDraftDetails] = useState([]);
  const [conflicts, setConflicts] = useState([]);
  const [activeCellEdit, setActiveCellEdit] = useState(null); // { day, periodNum, timeslotId, detail, timeslotObj }
  const [isDirty, setIsDirty] = useState(false);

  // Form selections for editing single cell
  const [selectedSubId, setSelectedSubId] = useState('');
  const [selectedStaffId, setSelectedStaffId] = useState('');
  const [selectedRoomId, setSelectedRoomId] = useState('');
  const [generationScope, setGenerationScope] = useState('ALL'); // 'ALL', 'DEPT_CA', 'DEPT_CS', 'SECTION'

  // Version Control Modal States
  const [showVersionModal, setShowVersionModal] = useState(false);
  const [versionsList, setVersionsList] = useState([]);
  const [loadingVersions, setLoadingVersions] = useState(false);
  const [newVersionNotes, setNewVersionNotes] = useState('');

  // Smart Repair Modal States
  const [showRepairModal, setShowRepairModal] = useState(false);
  const [repairStaffId, setRepairStaffId] = useState('');
  const [repairRoomId, setRepairRoomId] = useState('');
  const [repairDate, setRepairDate] = useState(() =>
    new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date())
  );
  const [repairReason, setRepairReason] = useState('Emergency Faculty Leave / Maintenance');
  const [repairResults, setRepairResults] = useState(null);
  const [repairing, setRepairing] = useState(false);

  // Diagnostics Modal States
  const [showDiagnosticsModal, setShowDiagnosticsModal] = useState(false);
  const [diagnosticsData, setDiagnosticsData] = useState(null);
  const [loadingDiagnostics, setLoadingDiagnostics] = useState(false);

  // Initial load
  useEffect(() => {
    const loadBasics = async () => {
      try {
        const [secs, staff, subs, rooms, history] = await Promise.all([
          adminApi.getSections(),
          adminApi.getStaff(),
          adminApi.getSubjects(),
          adminApi.getClassrooms(),
          adminApi.getImportHistory().catch(() => ({ batches: [] }))
        ]);
        setSections(secs);
        setStaffList(staff);
        setSubjectsList(subs);
        setClassroomsList(rooms);

        const batches = Array.isArray(history) ? history : (history?.batches || []);
        const yrs = Array.from(new Set([
          ...batches.map(b => b.academic_year).filter(Boolean),
          ...secs.map(s => s.academic_year).filter(Boolean),
        ]));
        if (yrs.length === 0 && secs.length > 0) {
          yrs.push('2026-27');
        }
        setAcademicYears(yrs);
        setAcademicYear(yrs[0] || '');
      } catch (e) {
        console.error(e);
        setError('Failed to load sections metadata.');
      }
    };
    loadBasics();
  }, []);

  // Fetch timetable for selected section
  const fetchSectionTimetable = async (sectionId) => {
    if (!sectionId) return;
    setLoading(true);
    setError('');
    setSuccess('');
    setConflicts([]);
    setIsDirty(false);
    try {
      const tt = await timetableApi.getSectionTimetable(sectionId);
      if (!tt || !tt.id) {
        setTimetable(null);
        setDraftDetails([]);
        setError('No active timetable generated yet for this section. Click auto-generate.');
      } else {
        setTimetable(tt);
        setDraftDetails(tt.details || []);
      }

      // Timeslots are constructed manually
      const baselineSlots = [];
      const days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday'];
      const slotTypes = {
        1: 'Regular', 2: 'Regular', 3: 'Regular',
        4: 'Break',
        5: 'Regular', 6: 'Regular'
      };
      const periodTimes = {
        1: { start: '08:15:00', end: '09:00:00' },
        2: { start: '09:00:00', end: '09:45:00' },
        3: { start: '09:45:00', end: '10:30:00' },
        4: { start: '10:30:00', end: '11:00:00' },
        5: { start: '11:00:00', end: '11:45:00' },
        6: { start: '11:45:00', end: '12:30:00' }
      };

      let currentId = 1;
      days.forEach(day => {
        for (let p = 1; p <= 6; p++) {
          baselineSlots.push({
            id: currentId++,
            day_of_week: day,
            period_number: p,
            start_time: periodTimes[p].start,
            end_time: periodTimes[p].end,
            slot_type: slotTypes[p]
          });
        }
      });
      setTimeslots(baselineSlots);

    } catch (err) {
      console.error(err);
      setError('No active timetable generated yet for this section. Click auto-generate.');
      setTimetable(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (selectedSectionId) {
      fetchSectionTimetable(selectedSectionId);
    }
  }, [selectedSectionId]);

  // Trigger CP-SAT Algorithmic Generation
  const handleGenerate = async () => {
    setLoading(true);
    setError('');
    setSuccess('');
    setGenerationLog('Connecting to Google OR-Tools CP-SAT Solver...');
    try {
      let options = { scope: 'ALL' };
      if (generationScope === 'DEPT_CA') {
        options = { scope: 'DEPARTMENT', department_id: 1 };
      } else if (generationScope === 'DEPT_CS') {
        options = { scope: 'DEPARTMENT', department_id: 2 };
      } else if (generationScope === 'SECTION' && selectedSectionId) {
        options = { scope: 'SECTION', section_id: Number(selectedSectionId) };
      }

      const res = await timetableApi.generate(academicYear, semester, options);
      setSuccess(res.message);
      setGenerationMetrics(res.metrics);
      setGenerationLog(`Solver solved successfully (${res.status || 'FEASIBLE'}). Timetables saved.`);
      if (selectedSectionId) {
        fetchSectionTimetable(selectedSectionId);
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Timetable optimization solver failed.');
      setGenerationLog('Constraint checking failed: Infeasible resource limit.');
    } finally {
      setLoading(false);
    }
  };

  // Perform Dry-run override validation check
  const runDryRunValidation = async (proposedDetails) => {
    if (!timetable) return;
    try {
      const valReq = proposedDetails.map(d => ({
        timeslot_id: d.timeslot_id,
        subject_id: d.subject_id,
        staff_id: d.staff_id,
        classroom_id: d.classroom_id
      }));

      const res = await timetableApi.validateOverride(timetable.id, valReq);
      setConflicts(res.conflicts);
      if (!res.is_valid) {
        setError('Dry-run check: Conflict warning flags raised.');
      } else {
        setError('');
      }
    } catch (e) {
      console.error(e);
    }
  };

  // Open Manual Edit Modal for specific or default slot
  const handleOpenManualEditModal = (targetDay = null, targetPeriod = null) => {
    if (!selectedSectionId) {
      setError('Please select a Section from the View Section dropdown first to manually edit its schedule.');
      return;
    }
    const day = targetDay || 'Monday';
    const periodNum = targetPeriod || 1;
    const ts = timeslots.find(t => t.day_of_week === day && t.period_number === periodNum);
    const detail = draftDetails.find(d => d.timeslot_id === ts?.id);
    handleCellClick({ day, periodNum, timeslotId: ts?.id, detail, timeslotObj: ts });
  };

  // Dynamically switch day or period inside the Manual Edit Modal
  const handleModalSlotChange = (newDay, newPeriod) => {
    const periodInt = parseInt(newPeriod);
    const ts = timeslots.find(t => t.day_of_week === newDay && t.period_number === periodInt);
    const detail = draftDetails.find(d => d.timeslot_id === ts?.id);
    setActiveCellEdit({
      day: newDay,
      periodNum: periodInt,
      timeslotId: ts?.id,
      detail,
      timeslotObj: ts
    });
    const currentSection = sections.find(s => s.id === parseInt(selectedSectionId));
    const defaultRoomId = (ts?.slot_type === 'Regular' && currentSection?.classroom_id) ? currentSection.classroom_id.toString() : '';

    if (detail) {
      setSelectedSubId(detail.subject_id);
      setSelectedStaffId(detail.staff_id);
      setSelectedRoomId(detail.classroom_id ? detail.classroom_id.toString() : defaultRoomId);
    } else {
      setSelectedSubId('');
      setSelectedStaffId('');
      setSelectedRoomId(defaultRoomId);
    }
  };

  // Cell Interaction click - opens Modal
  const handleCellClick = ({ day, periodNum, timeslotId, detail, timeslotObj }) => {
    setActiveCellEdit({ day, periodNum, timeslotId, detail, timeslotObj });
    const currentSection = sections.find(s => s.id === parseInt(selectedSectionId));
    const defaultRoomId = (timeslotObj?.slot_type === 'Regular' && currentSection?.classroom_id) ? currentSection.classroom_id.toString() : '';

    if (detail) {
      setSelectedSubId(detail.subject_id);
      setSelectedStaffId(detail.staff_id);
      setSelectedRoomId(detail.classroom_id ? detail.classroom_id.toString() : defaultRoomId);
    } else {
      setSelectedSubId('');
      setSelectedStaffId('');
      setSelectedRoomId(defaultRoomId);
    }
  };

  // Apply cell changes to local draft details and trigger dry-run check
  const handleApplyCellEdit = (e) => {
    e.preventDefault();
    if (!activeCellEdit) return;

    let targetTimeslotId = activeCellEdit.timeslotId;
    if (!targetTimeslotId) {
      const foundTs = timeslots.find(t => t.day_of_week === activeCellEdit.day && t.period_number === activeCellEdit.periodNum);
      targetTimeslotId = foundTs?.id;
    }
    if (!targetTimeslotId) return;

    // Find subject name & code for UI rendering
    const subObj = subjectsList.find(s => s.id === parseInt(selectedSubId));
    const staffObj = staffList.find(s => s.id === parseInt(selectedStaffId));
    const roomObj = classroomsList.find(r => r.id === parseInt(selectedRoomId));

    let updated = [...draftDetails];
    const existingIndex = updated.findIndex(d => d.timeslot_id === targetTimeslotId);

    if (!selectedSubId) {
      // If no subject selected, delete class mapping
      if (existingIndex > -1) {
        updated.splice(existingIndex, 1);
      }
    } else {
      const newItem = {
        id: activeCellEdit.detail?.id || Math.random(), // temp id
        timeslot_id: targetTimeslotId,
        subject_id: parseInt(selectedSubId),
        staff_id: parseInt(selectedStaffId),
        classroom_id: selectedRoomId ? parseInt(selectedRoomId) : null,
        subject_name: subObj ? subObj.name : 'Unknown',
        subject_code: subObj ? subObj.code : '',
        staff_name: staffObj ? staffObj.name : 'Unknown',
        room_number: roomObj ? roomObj.room_number : 'Online'
      };

      if (existingIndex > -1) {
        updated[existingIndex] = newItem;
      } else {
        updated.push(newItem);
      }
    }

    setDraftDetails(updated);
    setIsDirty(true);
    setActiveCellEdit(null);

    // Trigger validation on local proposed copy
    runDryRunValidation(updated);
  };

  // Save changes to DB
  const handleSaveOverrides = async () => {
    if (!timetable) return;
    setLoading(true);
    setError('');
    setSuccess('');
    try {
      const valReq = draftDetails.map(d => ({
        timeslot_id: d.timeslot_id,
        subject_id: d.subject_id,
        staff_id: d.staff_id,
        classroom_id: d.classroom_id
      }));
      const res = await timetableApi.saveOverride(timetable.id, valReq);
      setSuccess(res.message);
      setIsDirty(false);
      fetchSectionTimetable(selectedSectionId);
    } catch (err) {
      setError(err.response?.data?.detail?.message || 'Failed to save timetable overrides.');
      if (err.response?.data?.detail?.conflicts) {
        setConflicts(err.response.data.detail.conflicts);
      }
    } finally {
      setLoading(false);
    }
  };

  // Version Control Handlers
  const handleOpenVersions = async () => {
    if (!timetable?.id) {
      setError('Please select a section with an active timetable first.');
      return;
    }
    setLoadingVersions(true);
    setShowVersionModal(true);
    try {
      const data = await versionApi.listVersions(timetable.id);
      setVersionsList(data || []);
    } catch (err) {
      console.error('Failed to load timetable versions:', err);
    } finally {
      setLoadingVersions(false);
    }
  };

  const handleCreateSnapshot = async (e) => {
    e.preventDefault();
    if (!timetable?.id || !newVersionNotes) return;
    try {
      await versionApi.createVersion({
        timetable_id: timetable.id,
        change_notes: newVersionNotes,
        status: 'DRAFT'
      });
      setNewVersionNotes('');
      handleOpenVersions();
      setSuccess('Snapshot version created successfully!');
    } catch (err) {
      console.error('Failed to create snapshot:', err);
      setError(err.response?.data?.detail || 'Failed to create version snapshot.');
    }
  };

  const handleRollbackVersion = async (versionId) => {
    if (!window.confirm('Are you sure you want to rollback to this previous timetable version? The current active schedule will be restored to this snapshot.')) return;
    try {
      const res = await versionApi.rollbackVersion(versionId, 'Manual administrator rollback');
      setSuccess(res.message);
      setShowVersionModal(false);
      fetchSectionTimetable(selectedSectionId);
    } catch (err) {
      console.error('Failed to rollback version:', err);
      setError(err.response?.data?.detail || 'Failed to rollback version.');
    }
  };

  const handleApproveVersion = async (versionId) => {
    try {
      const res = await versionApi.approveVersion(versionId, 'Approved by Head of Department');
      setSuccess(res.message);
      handleOpenVersions();
    } catch (err) {
      console.error('Failed to approve version:', err);
    }
  };

  const handlePublishVersion = async (versionId) => {
    try {
      const res = await versionApi.publishVersion(versionId, 'Published official university version');
      setSuccess(res.message);
      handleOpenVersions();
    } catch (err) {
      console.error('Failed to publish version:', err);
    }
  };

  // Smart Timetable Repair Handler
  const handleRunRepair = async (e) => {
    e.preventDefault();
    if (!timetable?.id) {
      setError('Please select a section with an active timetable first.');
      return;
    }
    setRepairing(true);
    setRepairResults(null);
    try {
      const payload = {
        timetable_id: timetable.id,
        affected_staff_id: repairStaffId ? parseInt(repairStaffId) : null,
        affected_classroom_id: repairRoomId ? parseInt(repairRoomId) : null,
        date: repairDate,
        reason: repairReason
      };
      const res = await versionApi.repairTimetable(payload);
      setRepairResults(res);
      setSuccess(res.message);
      fetchSectionTimetable(selectedSectionId);
    } catch (err) {
      console.error('Failed to repair timetable:', err);
      setError(err.response?.data?.detail || 'Timetable repair failed.');
    } finally {
      setRepairing(false);
    }
  };

  // Diagnostics Handler
  const handleOpenDiagnostics = async () => {
    setLoadingDiagnostics(true);
    setShowDiagnosticsModal(true);
    try {
      const res = await versionApi.explainConflicts(academicYear, semester);
      setDiagnosticsData(res);
    } catch (err) {
      console.error('Failed to explain conflicts:', err);
      setDiagnosticsData({
        is_feasible: false,
        summary: 'Error contacting diagnostics engine.',
        conflicts: [],
        suggestions: ['Check server connection and retry.']
      });
    } finally {
      setLoadingDiagnostics(false);
    }
  };

  return (
    <div className="space-y-6 md:space-y-8">
      {/* Title */}
      <div>
        <h2 className="text-2xl md:text-3xl font-extrabold text-slate-900 dark:text-white tracking-tight">Interactive Timetable Editor</h2>
      </div>

      {/* Setup Config Panel */}
      <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-5 gap-4 glass-panel p-6 rounded-3xl items-end border border-slate-200 dark:border-slate-800">
        <div>
          <label className="block text-xs font-semibold text-slate-650 dark:text-slate-400 mb-1.5">Academic Year</label>
          <select
            value={academicYear}
            onChange={(e) => setAcademicYear(e.target.value)}
            disabled={academicYears.length === 0}
            className="w-full bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700/80 rounded-xl px-3 py-2 text-slate-850 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-brand-500 text-sm disabled:opacity-60"
          >
            {academicYears.length === 0 ? (
              <option value="">-- No Data Uploaded --</option>
            ) : (
              academicYears.map(yr => (
                <option key={yr} value={yr}>{yr}</option>
              ))
            )}
          </select>
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-650 dark:text-slate-400 mb-1.5">Target Semester</label>
          <input
            type="number"
            value={semester}
            onChange={(e) => setSemester(parseInt(e.target.value))}
            className="w-full bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700/80 rounded-xl px-3 py-2 text-slate-850 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-brand-500 text-sm"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-650 dark:text-slate-400 mb-1.5">Generation Scope</label>
          <select
            value={generationScope}
            onChange={(e) => setGenerationScope(e.target.value)}
            className="w-full bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700/80 rounded-xl px-3 py-2 text-slate-850 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-brand-500 text-sm"
          >
            <option value="ALL">All Sections ({sections.length})</option>
            {sections.some(s => categorizeSection(s) === 'CA') && (
              <option value="DEPT_CA">Dept. of Computer Applications</option>
            )}
            {sections.some(s => categorizeSection(s) === 'CS') && (
              <option value="DEPT_CS">Dept. of Computer Science</option>
            )}
            {sections.length > 0 && (
              <option value="SECTION">Single Selected Section</option>
            )}
          </select>
        </div>

        <div>
          <button
            onClick={handleGenerate}
            disabled={loading}
            className="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl bg-brand-600 hover:bg-brand-500 text-white font-bold transition-all text-sm shadow-md cursor-pointer disabled:opacity-50"
          >
            <Zap className="w-4.5 h-4.5 animate-pulse" />
            Auto-Solve Grid
          </button>
        </div>

        <div className="space-y-1">
          <div className="flex items-center justify-between">
            <label className="block text-xs font-semibold text-slate-650 dark:text-slate-400">
              View Section ({sections.length})
            </label>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => setSelectedDeptFilter('ALL')}
                className={`px-1.5 py-0.5 rounded text-[10px] font-extrabold transition-all cursor-pointer ${selectedDeptFilter === 'ALL'
                    ? 'bg-brand-600 text-white'
                    : 'text-slate-500 hover:text-slate-800 dark:hover:text-white'
                  }`}
                title="All Sections"
              >
                All ({sections.length})
              </button>
              {sections.some(s => categorizeSection(s) === 'CA') && (
                <button
                  type="button"
                  onClick={() => setSelectedDeptFilter('CA')}
                  className={`px-1.5 py-0.5 rounded text-[10px] font-extrabold transition-all cursor-pointer ${selectedDeptFilter === 'CA'
                      ? 'bg-blue-600 text-white'
                      : 'text-blue-600 dark:text-blue-400 hover:bg-blue-500/10'
                    }`}
                  title="Dept of Computer Applications"
                >
                  CA
                </button>
              )}
              {sections.some(s => categorizeSection(s) === 'CS') && (
                <button
                  type="button"
                  onClick={() => setSelectedDeptFilter('CS')}
                  className={`px-1.5 py-0.5 rounded text-[10px] font-extrabold transition-all cursor-pointer ${selectedDeptFilter === 'CS'
                      ? 'bg-cyan-600 text-white'
                      : 'text-cyan-600 dark:text-cyan-400 hover:bg-cyan-500/10'
                    }`}
                  title="Dept of Computer Science"
                >
                  CS
                </button>
              )}
            </div>
          </div>
          <select
            value={selectedSectionId}
            onChange={(e) => setSelectedSectionId(e.target.value)}
            className="w-full bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700/80 rounded-xl px-3 py-2 text-slate-850 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-brand-500 text-sm"
          >
            <option value="">Select Section</option>
            {renderGroupedSectionOptions(sections, selectedDeptFilter, s => `${s.name} (Sem ${s.semester})`)}
          </select>
        </div>
      </div>

      {/* Advanced Optimization & Version Control Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 p-4 bg-slate-100/80 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-700/80 rounded-2xl">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-bold text-slate-500 uppercase tracking-wider pl-1">
            Tools:
          </span>

          <button
            onClick={() => handleOpenManualEditModal()}
            className="flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-extrabold rounded-xl bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-500 hover:to-teal-500 text-white transition-all shadow-md shadow-emerald-600/20 active:scale-95 cursor-pointer ring-1 ring-emerald-400/40"
            title="Manually edit or override any period slot in the schedule"
          >
            <Edit3 className="w-3.5 h-3.5" />
            Manual Edit / Modify Slot
          </button>

          <button
            onClick={handleOpenVersions}
            className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-bold rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-slate-800 dark:text-slate-200 hover:border-brand-500 hover:text-brand-600 transition-all shadow-xs"
          >
            <History className="w-3.5 h-3.5 text-brand-500" />
            Version History & Rollback
          </button>

          <button
            onClick={() => setShowRepairModal(true)}
            className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-bold rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-slate-800 dark:text-slate-200 hover:border-indigo-500 hover:text-indigo-600 transition-all shadow-xs"
          >
            <Wrench className="w-3.5 h-3.5 text-indigo-500" />
            Intelligent Timetable Repair
          </button>

          <button
            onClick={handleOpenDiagnostics}
            className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-bold rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-slate-800 dark:text-slate-200 hover:border-amber-500 hover:text-amber-600 transition-all shadow-xs"
          >
            <FileSearch className="w-3.5 h-3.5 text-amber-500" />
            Explain Diagnostics
          </button>
        </div>

        {timetable?.version && (
          <div className="text-xs font-bold text-slate-500 flex items-center gap-2">
            <span>Current: <strong className="text-brand-600">v{timetable.version}</strong></span>
            <span className="px-2 py-0.5 rounded-full text-[10px] bg-green-500/10 text-green-600 font-extrabold uppercase">
              {timetable.is_published ? 'Published' : 'Draft'}
            </span>
          </div>
        )}
      </div>

      {/* Logging output */}
      {generationLog && (
        <div className="p-3 bg-slate-200/40 dark:bg-slate-950/40 rounded-xl border border-slate-200 dark:border-slate-800 text-[10px] font-mono text-slate-550 dark:text-slate-400 max-h-24 overflow-y-auto">
          {generationLog}
        </div>
      )}

      {/* Solver Constraint Compliance Metrics Panel */}
      {generationMetrics && (
        <div className="glass-panel p-6 rounded-3xl border border-slate-200 dark:border-slate-800 space-y-4 animate-fade-in">
          <h3 className="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2 uppercase tracking-wider">
            <Activity className="w-4.5 h-4.5 text-brand-500 dark:text-brand-400" />
            Solver Compliance Metrics
          </h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-5 gap-4">
            <div className="bg-slate-100/50 dark:bg-slate-950/30 border border-slate-200 dark:border-slate-800/60 p-4 rounded-2xl text-center">
              <div className="text-[10px] text-slate-550 dark:text-slate-400 font-bold uppercase tracking-wider">Zero Free Period</div>
              <div className="text-lg font-extrabold text-green-600 dark:text-green-400 mt-1">
                {generationMetrics.zero_free_period_compliance} / {sections.length}
              </div>
              <div className="text-[9px] text-slate-500 mt-0.5">Sections compliant</div>
            </div>
            <div className="bg-slate-100/50 dark:bg-slate-950/30 border border-slate-200 dark:border-slate-800/60 p-4 rounded-2xl text-center">
              <div className="text-[10px] text-slate-550 dark:text-slate-400 font-bold uppercase tracking-wider">Project Cadence</div>
              <div className="text-lg font-extrabold text-brand-600 dark:text-brand-400 mt-1">
                {generationMetrics.project_cadence_compliance} / {sections.length}
              </div>
              <div className="text-[9px] text-slate-500 mt-0.5">Sections compliant</div>
            </div>
            <div className="bg-slate-100/50 dark:bg-slate-950/30 border border-slate-200 dark:border-slate-800/60 p-4 rounded-2xl text-center">
              <div className="text-[10px] text-slate-550 dark:text-slate-400 font-bold uppercase tracking-wider">Daily Coverage</div>
              <div className="text-lg font-extrabold text-brand-600 dark:text-brand-400 mt-1">
                {generationMetrics.daily_coverage_compliance} / {sections.length}
              </div>
              <div className="text-[9px] text-slate-500 mt-0.5">Sections compliant</div>
            </div>
            <div className="bg-slate-100/50 dark:bg-slate-950/30 border border-slate-200 dark:border-slate-800/60 p-4 rounded-2xl text-center">
              <div className="text-[10px] text-slate-550 dark:text-slate-400 font-bold uppercase tracking-wider">Max Load/Day</div>
              <div className="text-lg font-extrabold text-yellow-600 dark:text-yellow-500 mt-1">
                {generationMetrics.max_daily_staff_load} periods
              </div>
              <div className="text-[9px] text-slate-500 mt-0.5">Per staff member</div>
            </div>
            <div className="bg-slate-100/50 dark:bg-slate-950/30 border border-slate-200 dark:border-slate-800/60 p-4 rounded-2xl text-center col-span-1 sm:col-span-2 md:col-span-1">
              <div className="text-[10px] text-slate-550 dark:text-slate-400 font-bold uppercase tracking-wider">Staff Idle Gaps</div>
              <div className="text-lg font-extrabold text-green-600 dark:text-green-400 mt-1">
                {generationMetrics.total_staff_idle_gaps}
              </div>
              <div className="text-[9px] text-slate-500 mt-0.5">Gaps minimized</div>
            </div>
          </div>
        </div>
      )}

      {/* Errors / Warnings / Conflicts Alert Area */}
      {error && (
        <div className="p-4 rounded-xl bg-red-50 dark:bg-red-950/20 border border-red-200 dark:border-red-500/30 flex flex-col gap-2 text-red-650 dark:text-red-400 text-sm">
          <div className="flex items-center gap-3">
            <AlertTriangle className="w-5 h-5 shrink-0" />
            <span>{error}</span>
          </div>
          {conflicts.length > 0 && (
            <ul className="list-disc pl-8 mt-2 space-y-1 text-xs text-red-700 dark:text-red-300">
              {conflicts.map((c, idx) => (
                <li key={idx}>{c.description}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      {success && (
        <div className="p-4 rounded-xl bg-green-50 dark:bg-green-950/20 border border-green-200 dark:border-green-500/30 flex items-center gap-3 text-green-700 dark:text-green-400 text-sm">
          <CheckCircle className="w-5 h-5 text-green-600 dark:text-green-400 shrink-0" />
          <span>{success}</span>
        </div>
      )}

      {/* Actions (Save draft overrides) */}
      {isDirty && (
        <div className="flex flex-col sm:flex-row justify-end gap-3 p-4 bg-brand-500/5 dark:bg-brand-950/10 border border-brand-500/20 rounded-2xl animate-fade-in">
          <div className="text-xs text-brand-700 dark:text-brand-300 font-medium self-center mb-2 sm:mb-0 text-center sm:text-left">
            You have unsaved overrides. Please review dry-run alerts before saving.
          </div>
          <button
            onClick={handleSaveOverrides}
            disabled={loading || conflicts.length > 0}
            className="flex items-center justify-center gap-2 px-5 py-2 rounded-xl bg-brand-600 hover:bg-brand-500 disabled:opacity-50 text-white font-bold text-xs transition-all shadow-md w-full sm:w-auto"
          >
            <Save className="w-4 h-4" />
            Save Overrides (v{timetable?.version ? timetable.version + 1 : 2})
          </button>
        </div>
      )}

      {/* Main Grid View */}
      {selectedSectionId && timetable ? (
        <div className="space-y-4">
          <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-2">
            <h3 className="text-md font-bold text-slate-800 dark:text-slate-200">
              Timetable Schedule for Section: <span className="text-brand-600 dark:text-brand-400 font-extrabold">{sections.find(s => s.id === parseInt(selectedSectionId))?.name}</span>
            </h3>
            <span className="text-xs text-slate-500">
              Version: {timetable.version} | Active status
            </span>
          </div>

          {/* Manual Editing Feature Banner */}
          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 p-3.5 bg-gradient-to-r from-emerald-500/10 via-teal-500/10 to-transparent border border-emerald-500/30 rounded-2xl">
            <div className="flex items-center gap-2.5">
              <span className="p-2 rounded-xl bg-emerald-500 text-white shadow-sm shadow-emerald-500/30">
                <Edit3 className="w-4 h-4" />
              </span>
              <div>
                <div className="text-xs font-bold text-emerald-900 dark:text-emerald-200 flex items-center gap-2">
                  Manual Edit Option Active
                  <span className="px-2 py-0.5 rounded-full text-[10px] bg-emerald-500/20 text-emerald-700 dark:text-emerald-300 font-extrabold uppercase">
                    Ready
                  </span>
                </div>
                <div className="text-[11px] text-emerald-750 dark:text-emerald-400">
                  Click on any period slot directly in the matrix below to modify it, or use the <strong>Manual Edit Slot</strong> button.
                </div>
              </div>
            </div>
            <button
              onClick={() => handleOpenManualEditModal()}
              className="px-3.5 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-xs shadow-md flex items-center gap-1.5 transition-all active:scale-95 cursor-pointer shrink-0"
            >
              <Pencil className="w-3.5 h-3.5" />
              Manual Edit Slot
            </button>
          </div>

          <TimetableGrid
            details={draftDetails}
            timeslots={timeslots}
            isEditable={true}
            onCellClick={handleCellClick}
            conflicts={conflicts}
            projectDays={
              sections.find(s => s.id === parseInt(selectedSectionId))?.project_days
                ? sections.find(s => s.id === parseInt(selectedSectionId)).project_days.split(',')
                : ['Monday', 'Wednesday', 'Friday']
            }
          />
        </div>
      ) : (
        <div className="text-center py-20 border border-dashed border-slate-200 dark:border-slate-800 rounded-3xl text-slate-500 flex flex-col items-center justify-center gap-3">
          <HelpCircle className="w-8 h-8 text-slate-400" />
          <span className="text-slate-650 dark:text-slate-450">Select a Section to load the timetable matrix, or click "Auto-Solve Grid" to generate.</span>
          <p className="text-xs text-slate-400 dark:text-slate-500 max-w-md">
            Once loaded, you can manually modify or override any period slot by clicking directly on the cell or using the "Manual Edit / Modify Slot" button.
          </p>
        </div>
      )}

      {/* Cell Editor Modal */}
      {activeCellEdit && (
        <div className="fixed inset-0 bg-slate-900/60 dark:bg-slate-950/80 backdrop-blur-sm flex justify-center items-center z-50 p-4">
          <div className="glass-panel p-6 md:p-8 rounded-3xl w-full max-w-lg border border-slate-200 dark:border-slate-800 space-y-5 animate-scale-in">
            <div className="flex items-start justify-between">
              <div>
                <h3 className="text-lg font-extrabold text-slate-900 dark:text-white uppercase tracking-wide flex items-center gap-2">
                  <Edit3 className="w-5 h-5 text-emerald-600 dark:text-emerald-400" />
                  Manual Slot Editor
                </h3>
                <p className="text-xs text-slate-550 dark:text-slate-400 mt-1">
                  Section: <strong className="text-brand-600 dark:text-brand-400">{sections.find(s => s.id === parseInt(selectedSectionId))?.name}</strong> • Manual Schedule Modification
                </p>
              </div>
              <button
                type="button"
                onClick={() => setActiveCellEdit(null)}
                className="p-1 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-slate-200"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Target Day and Period Selectors */}
            <div className="grid grid-cols-2 gap-3 p-3 bg-slate-100/70 dark:bg-slate-900/60 rounded-2xl border border-slate-200 dark:border-slate-800">
              <div>
                <label className="block text-[10px] font-bold text-slate-500 uppercase tracking-wider mb-1">
                  Day of Week
                </label>
                <select
                  value={activeCellEdit.day}
                  onChange={(e) => handleModalSlotChange(e.target.value, activeCellEdit.periodNum)}
                  className="w-full bg-white dark:bg-slate-850 border border-slate-200 dark:border-slate-700 rounded-xl px-2.5 py-1.5 text-xs font-semibold text-slate-800 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-brand-500"
                >
                  {['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday'].map(d => (
                    <option key={d} value={d}>{d}</option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-[10px] font-bold text-slate-500 uppercase tracking-wider mb-1">
                  Period / Hour
                </label>
                <select
                  value={activeCellEdit.periodNum}
                  onChange={(e) => handleModalSlotChange(activeCellEdit.day, e.target.value)}
                  className="w-full bg-white dark:bg-slate-850 border border-slate-200 dark:border-slate-700 rounded-xl px-2.5 py-1.5 text-xs font-semibold text-slate-850 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-brand-500"
                >
                  <option value="1">Hour 1 (08:15 - 09:00)</option>
                  <option value="2">Hour 2 (09:00 - 09:45)</option>
                  <option value="3">Hour 3 (09:45 - 10:30)</option>
                  <option value="4">Hour 4 (10:30 - 11:00 Break)</option>
                  <option value="5">Hour 5 (11:00 - 11:45)</option>
                  <option value="6">Hour 6 (11:45 - 12:30)</option>
                </select>
              </div>
            </div>

            {/* Current Slot Info Status */}
            {activeCellEdit.detail ? (
              <div className="p-3 rounded-xl bg-blue-50 dark:bg-blue-950/30 border border-blue-200 dark:border-blue-800/40 text-[11px] text-blue-900 dark:text-blue-200 flex items-center justify-between">
                <div>
                  <span className="font-bold text-blue-700 dark:text-blue-300">Currently Scheduled:</span> {activeCellEdit.detail.subject_code} - {activeCellEdit.detail.subject_name}
                  <div className="text-[10px] text-blue-600/80 dark:text-blue-400 mt-0.5">Faculty: {activeCellEdit.detail.staff_name} • Room: {activeCellEdit.detail.room_number || 'Online'}</div>
                </div>
              </div>
            ) : activeCellEdit.timeslotObj?.slot_type === 'Break' ? (
              <div className="p-3 rounded-xl bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800/40 text-[11px] text-amber-900 dark:text-amber-200">
                ☕ <strong>Institutional Break Period:</strong> You can assign a subject or leave empty as standard break.
              </div>
            ) : (
              <div className="p-3 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-[11px] text-slate-500">
                ✨ <strong>Slot is currently free / unallocated.</strong> Select subject and faculty below to assign.
              </div>
            )}

            <form onSubmit={handleApplyCellEdit} className="space-y-4">
              <div>
                <label className="block text-xs text-slate-650 dark:text-slate-400 mb-1">
                  Subject Assignment
                </label>
                <select
                  value={selectedSubId}
                  onChange={(e) => setSelectedSubId(e.target.value)}
                  className="w-full bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700/80 rounded-xl px-3 py-2 text-slate-850 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-brand-500 text-sm"
                >
                  <option value="">-- Free Slot (Clear / Empty) --</option>
                  {subjectsList.map(s => (
                    <option key={s.id} value={s.id}>{s.code} - {s.name}</option>
                  ))}
                </select>
              </div>

              {selectedSubId && (
                <>
                  <div>
                    <label className="block text-xs text-slate-650 dark:text-slate-400 mb-1">
                      Faculty Member / Instructor
                    </label>
                    <select
                      required
                      value={selectedStaffId}
                      onChange={(e) => setSelectedStaffId(e.target.value)}
                      className="w-full bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700/80 rounded-xl px-3 py-2 text-slate-850 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-brand-500 text-sm"
                    >
                      <option value="">Select Instructor</option>
                      {staffList.map(s => (
                        <option key={s.id} value={s.id}>{s.name}</option>
                      ))}
                    </select>
                  </div>

                  {activeCellEdit.timeslotObj?.slot_type === 'Regular' && (
                    <div>
                      <label className="block text-xs text-slate-650 dark:text-slate-400 mb-1">Classroom Location</label>
                      {(() => {
                        const currentSection = sections.find(s => s.id === parseInt(selectedSectionId));
                        if (currentSection && currentSection.classroom_id) {
                          const desRoom = classroomsList.find(r => r.id === currentSection.classroom_id);
                          return (
                            <div className="w-full bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700/80 rounded-xl px-3 py-2 text-slate-750 dark:text-slate-350 text-sm font-semibold">
                              {desRoom ? `${desRoom.room_number} (Cap: ${desRoom.capacity})` : 'Designated Homeroom'}
                            </div>
                          );
                        }
                        return (
                          <select
                            required
                            value={selectedRoomId}
                            onChange={(e) => setSelectedRoomId(e.target.value)}
                            className="w-full bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700/80 rounded-xl px-3 py-2 text-slate-850 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-brand-500 text-sm"
                          >
                            <option value="">Select Room</option>
                            {classroomsList.map(r => (
                              <option key={r.id} value={r.id}>{r.room_number} (Cap: {r.capacity})</option>
                            ))}
                          </select>
                        );
                      })()}
                    </div>
                  )}
                </>
              )}

              <div className="flex gap-3 pt-4 border-t border-slate-200 dark:border-slate-800">
                <button
                  type="button"
                  onClick={() => setActiveCellEdit(null)}
                  className="flex-1 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 font-bold text-xs transition-all cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="flex-1 py-2.5 rounded-xl bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-500 hover:to-teal-500 text-white font-bold text-xs transition-all shadow-md cursor-pointer active:scale-95 flex items-center justify-center gap-1.5"
                >
                  <Check className="w-4 h-4" />
                  Apply Slot Modification
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
      {/* Version Control & Rollback Modal */}
      {showVersionModal && (
        <div className="fixed inset-0 bg-slate-900/60 dark:bg-slate-950/80 backdrop-blur-sm flex justify-center items-center z-50 p-4">
          <div className="glass-panel p-6 md:p-8 rounded-3xl w-full max-w-2xl border border-slate-200 dark:border-slate-800 space-y-6 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between border-b border-slate-200 dark:border-slate-800 pb-4">
              <div className="flex items-center gap-2.5">
                <History className="w-5 h-5 text-brand-600" />
                <h3 className="text-lg font-bold text-slate-900 dark:text-white">
                  Timetable Version Control & Rollback
                </h3>
              </div>
              <button
                onClick={() => setShowVersionModal(false)}
                className="p-1 rounded-xl text-slate-400 hover:text-slate-600"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Create Snapshot Form */}
            <form onSubmit={handleCreateSnapshot} className="flex gap-2">
              <input
                type="text"
                required
                placeholder="Describe changes (e.g. Added Lab Hours, Room adjustment)..."
                value={newVersionNotes}
                onChange={(e) => setNewVersionNotes(e.target.value)}
                className="flex-1 px-3 py-2 text-xs rounded-xl bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-850 dark:text-white focus:outline-none focus:ring-2 focus:ring-brand-500"
              />
              <button
                type="submit"
                className="px-4 py-2 text-xs font-bold text-white bg-brand-600 hover:bg-brand-500 rounded-xl shadow-md transition-all shrink-0"
              >
                Save Snapshot
              </button>
            </form>

            {/* Version List Table */}
            <div className="border border-slate-200 dark:border-slate-800 rounded-2xl overflow-hidden">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400 font-bold uppercase text-[10px]">
                    <th className="p-3">Ver #</th>
                    <th className="p-3">Status</th>
                    <th className="p-3">Change Notes</th>
                    <th className="p-3">Timestamp</th>
                    <th className="p-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {versionsList.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="p-6 text-center text-slate-400">
                        {loadingVersions ? 'Loading snapshots...' : 'No historical version snapshots created yet.'}
                      </td>
                    </tr>
                  ) : (
                    versionsList.map((ver) => (
                      <tr key={ver.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                        <td className="p-3 font-bold font-mono text-brand-600">v{ver.version_number}</td>
                        <td className="p-3">
                          <span className={`px-2 py-0.5 rounded-full text-[9px] font-extrabold uppercase ${ver.status === 'PUBLISHED'
                              ? 'bg-green-500/10 text-green-600'
                              : ver.status === 'APPROVED'
                                ? 'bg-brand-500/10 text-brand-600'
                                : 'bg-slate-200 dark:bg-slate-700 text-slate-600 dark:text-slate-300'
                            }`}>
                            {ver.status}
                          </span>
                        </td>
                        <td className="p-3 font-medium text-slate-700 dark:text-slate-300 max-w-[200px] truncate">
                          {ver.change_notes || 'Algorithmic baseline generation'}
                        </td>
                        <td className="p-3 text-slate-400 text-[10px]">
                          {new Date(ver.created_at).toLocaleString([], { dateStyle: 'short', timeStyle: 'short' })}
                        </td>
                        <td className="p-3 text-right">
                          <div className="inline-flex items-center gap-1.5">
                            {ver.status !== 'PUBLISHED' && (
                              <button
                                onClick={() => handlePublishVersion(ver.id)}
                                className="px-2 py-1 text-[10px] font-bold rounded-lg bg-green-500/10 text-green-600 hover:bg-green-500/20"
                                title="Publish this version"
                              >
                                Publish
                              </button>
                            )}
                            <button
                              onClick={() => handleRollbackVersion(ver.id)}
                              className="px-2 py-1 text-[10px] font-bold rounded-lg bg-red-500/10 text-red-600 hover:bg-red-500/20 flex items-center gap-1"
                              title="Restore timetable to this snapshot"
                            >
                              <RotateCcw className="w-3 h-3" />
                              Rollback
                            </button>
                          </div>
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

      {/* Smart Timetable Repair Modal */}
      {showRepairModal && (
        <div className="fixed inset-0 bg-slate-900/60 dark:bg-slate-950/80 backdrop-blur-sm flex justify-center items-center z-50 p-4">
          <div className="glass-panel p-6 md:p-8 rounded-3xl w-full max-w-lg border border-slate-200 dark:border-slate-800 space-y-6 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between border-b border-slate-200 dark:border-slate-800 pb-4">
              <div className="flex items-center gap-2.5">
                <Wrench className="w-5 h-5 text-indigo-500" />
                <h3 className="text-lg font-bold text-slate-900 dark:text-white">
                  Intelligent Timetable Repair
                </h3>
              </div>
              <button
                onClick={() => setShowRepairModal(false)}
                className="p-1 rounded-xl text-slate-400 hover:text-slate-600"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <p className="text-xs text-slate-500 leading-relaxed">
              When a faculty member is on leave or a room is under maintenance, Smart Repair preserves all unaffected classes, finds qualified substitute faculty without clashes, and snapshots the repair.
            </p>

            <form onSubmit={handleRunRepair} className="space-y-4">
              <div>
                <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                  Affected Faculty Member (On Leave / Absent)
                </label>
                <select
                  value={repairStaffId}
                  onChange={(e) => setRepairStaffId(e.target.value)}
                  className="w-full px-3 py-2 text-xs rounded-xl bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-850 dark:text-white focus:outline-none focus:ring-2 focus:ring-brand-500"
                >
                  <option value="">-- None (No Faculty Disruption) --</option>
                  {staffList.map((st) => (
                    <option key={st.id} value={st.id}>
                      {st.name} ({st.department?.name || 'Faculty'})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                  Affected Classroom (Under Maintenance / Unavailable)
                </label>
                <select
                  value={repairRoomId}
                  onChange={(e) => setRepairRoomId(e.target.value)}
                  className="w-full px-3 py-2 text-xs rounded-xl bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-850 dark:text-white focus:outline-none focus:ring-2 focus:ring-brand-500"
                >
                  <option value="">-- None (No Room Disruption) --</option>
                  {classroomsList.map((rm) => (
                    <option key={rm.id} value={rm.id}>
                      {rm.room_number} ({rm.building_name} - Cap: {rm.capacity})
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                    Disruption Date
                  </label>
                  <input
                    type="date"
                    required
                    value={repairDate}
                    onChange={(e) => setRepairDate(e.target.value)}
                    className="w-full px-3 py-2 text-xs rounded-xl bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-850 dark:text-white focus:outline-none focus:ring-2 focus:ring-brand-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                    Disruption Reason
                  </label>
                  <input
                    type="text"
                    required
                    value={repairReason}
                    onChange={(e) => setRepairReason(e.target.value)}
                    className="w-full px-3 py-2 text-xs rounded-xl bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-850 dark:text-white focus:outline-none focus:ring-2 focus:ring-brand-500"
                  />
                </div>
              </div>

              <div className="pt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowRepairModal(false)}
                  className="px-4 py-2 text-xs font-bold text-slate-650 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 rounded-xl"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={repairing || (!repairStaffId && !repairRoomId)}
                  className="px-5 py-2 text-xs font-bold text-white bg-indigo-600 hover:bg-indigo-500 rounded-xl shadow-md transition-all disabled:opacity-50 flex items-center gap-2"
                >
                  <Wrench className="w-3.5 h-3.5" />
                  {repairing ? 'Re-optimizing Grid...' : 'Execute Intelligent Repair'}
                </button>
              </div>
            </form>

            {/* Repair Result Report */}
            {repairResults && (
              <div className="p-4 rounded-2xl bg-indigo-500/10 border border-indigo-500/20 space-y-2 text-xs">
                <div className="flex items-center gap-2 font-bold text-indigo-700 dark:text-indigo-300">
                  <CheckCircle2 className="w-4 h-4 text-green-500" />
                  <span>{repairResults.message}</span>
                </div>
                <div className="text-[11px] text-slate-600 dark:text-slate-400">
                  Classes Repaired: <strong className="text-slate-900 dark:text-white">{repairResults.classes_repaired_count}</strong> • Change Logs Recorded: <strong className="text-slate-900 dark:text-white">{repairResults.change_logs?.length || 0}</strong>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* AI Conflict Diagnostics Modal */}
      {showDiagnosticsModal && (
        <div className="fixed inset-0 bg-slate-900/60 dark:bg-slate-950/80 backdrop-blur-sm flex justify-center items-center z-50 p-4">
          <div className="glass-panel p-6 md:p-8 rounded-3xl w-full max-w-2xl border border-slate-200 dark:border-slate-800 space-y-6 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between border-b border-slate-200 dark:border-slate-800 pb-4">
              <div className="flex items-center gap-2.5">
                <FileSearch className="w-5 h-5 text-amber-500" />
                <h3 className="text-lg font-bold text-slate-900 dark:text-white">
                  Explainable Scheduling Diagnostics
                </h3>
              </div>
              <button
                onClick={() => setShowDiagnosticsModal(false)}
                className="p-1 rounded-xl text-slate-400 hover:text-slate-600"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {loadingDiagnostics ? (
              <div className="p-12 text-center text-slate-400">
                <Activity className="w-8 h-8 animate-spin mx-auto mb-2 text-brand-500" />
                <p className="text-xs font-semibold">Running constraint satisfiability checks across all sections...</p>
              </div>
            ) : diagnosticsData ? (
              <div className="space-y-4">
                <div className={`p-4 rounded-2xl border flex items-center justify-between ${diagnosticsData.is_feasible
                    ? 'bg-green-500/10 text-green-800 dark:text-green-300 border-green-500/20'
                    : 'bg-amber-500/10 text-amber-800 dark:text-amber-300 border-amber-500/20'
                  }`}>
                  <div className="flex items-center gap-2.5">
                    {diagnosticsData.is_feasible ? (
                      <CheckCircle2 className="w-5 h-5 text-green-600" />
                    ) : (
                      <AlertCircle className="w-5 h-5 text-amber-600" />
                    )}
                    <span className="text-xs font-bold">{diagnosticsData.summary}</span>
                  </div>
                  <span className="text-[10px] font-extrabold uppercase px-2 py-0.5 rounded-full bg-white dark:bg-slate-900 border">
                    {diagnosticsData.is_feasible ? 'FEASIBLE' : 'DIAGNOSTICS RAISED'}
                  </span>
                </div>

                {/* Conflicts Breakdown */}
                {diagnosticsData.conflicts?.length > 0 && (
                  <div className="space-y-2">
                    <h4 className="text-xs font-bold text-slate-700 dark:text-slate-300 uppercase tracking-wider">
                      Identified Constraint Bottlenecks ({diagnosticsData.conflicts.length})
                    </h4>
                    {diagnosticsData.conflicts.map((conf, idx) => (
                      <div key={idx} className="p-3 rounded-2xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700/80 text-xs space-y-1">
                        <div className="flex items-center justify-between">
                          <span className="font-extrabold text-slate-900 dark:text-white">
                            {conf.category?.replace(/_/g, ' ')}
                          </span>
                          <span className={`text-[9px] font-bold px-2 py-0.5 rounded-full uppercase ${conf.severity === 'HIGH' ? 'bg-red-500/10 text-red-600' : 'bg-amber-500/10 text-amber-600'
                            }`}>
                            {conf.severity} SEVERITY
                          </span>
                        </div>
                        <p className="text-slate-600 dark:text-slate-400 text-[11px] leading-relaxed">
                          {conf.explanation}
                        </p>
                      </div>
                    ))}
                  </div>
                )}

                {/* Recommendations */}
                {diagnosticsData.suggestions?.length > 0 && (
                  <div className="p-4 rounded-2xl bg-brand-500/5 dark:bg-brand-950/20 border border-brand-500/20 text-xs space-y-2">
                    <h4 className="font-bold text-brand-700 dark:text-brand-300 uppercase tracking-wider text-[10px]">
                      Recommended Remediation Steps:
                    </h4>
                    <ul className="list-disc pl-5 space-y-1 text-slate-650 dark:text-slate-300 text-[11px]">
                      {diagnosticsData.suggestions.map((sug, idx) => (
                        <li key={idx}>{sug}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            ) : null}
          </div>
        </div>
      )}
    </div>
  );
};

export default TimetableEditor;
