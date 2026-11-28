import React, { useState, useEffect, useRef } from 'react';
import {
  Building, Layers, BookOpen, Users, DoorOpen, Award, CheckCircle2,
  ChevronDown, ChevronRight, Play, RefreshCw, AlertCircle, ShieldCheck,
  Download, Upload, FileSpreadsheet
} from 'lucide-react';
import { hierarchyApi, timetableApi, adminApi } from '../services/api';

export default function AcademicHierarchy({ onNavigateToTimetable }) {
  const [tree, setTree] = useState(null);
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // Expanded nodes state
  const [expandedDepts, setExpandedDepts] = useState({ 1: true, 2: true });
  const [expandedProgs, setExpandedProgs] = useState({ 1: true, 2: true, 3: true, 4: true, 5: true, 6: true });

  // Generation Modal / State
  const [generating, setGenerating] = useState(false);
  const [genSuccessMsg, setGenSuccessMsg] = useState(null);

  // Department-specific upload states
  const [uploadingDept, setUploadingDept] = useState({});
  const fileInputRefs = useRef({});

  const handleDownloadDeptTemplate = async (deptId, deptCode) => {
    try {
      const blob = await adminApi.downloadDepartmentTemplate(deptId);
      const url = window.URL.createObjectURL(new Blob([blob]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `${deptCode || 'DEPT'}_Timetable_Template.xlsx`);
      document.body.appendChild(link);
      link.click();
      link.parentNode.removeChild(link);
    } catch (err) {
      console.error('Failed to download department template:', err);
      setError('Failed to download department template.');
    }
  };

  const handleFileChange = async (deptId, deptName, e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingDept(prev => ({ ...prev, [deptId]: true }));
    setError(null);
    try {
      const res = await adminApi.uploadDepartmentExcel(file, deptId, true);
      setGenSuccessMsg(res.message || `Successfully updated ${deptName} via Excel upload.`);
      setTimeout(() => setGenSuccessMsg(null), 8000);
      await fetchHierarchy();
    } catch (err) {
      console.error('Upload department error:', err);
      setError(err.response?.data?.detail || `Failed to upload Excel for ${deptName}.`);
    } finally {
      setUploadingDept(prev => ({ ...prev, [deptId]: false }));
      if (e.target) e.target.value = '';
    }
  };

  const fetchHierarchy = async () => {
    setLoading(true);
    setError(null);
    try {
      const [treeData, summaryData] = await Promise.all([
        hierarchyApi.getTree(),
        hierarchyApi.getSummary()
      ]);
      setTree(treeData);
      setSummary(summaryData);
    } catch (err) {
      console.error('Error fetching academic hierarchy:', err);
      setError('Failed to load academic hierarchy. Please ensure backend is running.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchHierarchy();
  }, []);

  const toggleDept = (deptId) => {
    setExpandedDepts(prev => ({ ...prev, [deptId]: !prev[deptId] }));
  };

  const toggleProg = (progId) => {
    setExpandedProgs(prev => ({ ...prev, [progId]: !prev[progId] }));
  };

  const handleGenerateScoped = async (scope, deptId = null, progId = null, label = "") => {
    setGenerating(true);
    setGenSuccessMsg(null);
    setError(null);
    try {
      const res = await timetableApi.generate('2024-2025', 1, {
        scope,
        department_id: deptId,
        program_id: progId
      });
      setGenSuccessMsg(`Successfully generated conflict-free timetable for ${label} (${res.status || 'FEASIBLE'}). Protected published schedules.`);
      setTimeout(() => setGenSuccessMsg(null), 6000);
    } catch (err) {
      console.error('Generation error:', err);
      setError(err.response?.data?.detail || 'Timetable generation encountered a conflict.');
    } finally {
      setGenerating(false);
    }
  };

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center p-16 space-y-4 text-slate-400">
        <RefreshCw className="w-8 h-8 animate-spin text-indigo-400" />
        <p className="text-sm font-medium">Loading Academic Hierarchy structure...</p>
      </div>
    );
  }

  const faculty = tree?.faculties?.[0];

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="relative overflow-hidden rounded-3xl bg-gradient-to-r from-indigo-500/10 via-purple-500/10 to-brand-500/5 dark:from-indigo-900/40 dark:via-purple-900/30 dark:to-slate-900/60 border border-indigo-200/80 dark:border-indigo-500/20 p-6 md:p-8 backdrop-blur-xl shadow-xs">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 text-indigo-600 dark:text-indigo-400 text-xs font-bold uppercase tracking-wider mb-1.5">
              <Building className="w-4 h-4" />
              SRM University — Academic Management Hierarchy
            </div>
            <h1 className="text-2xl md:text-3xl font-extrabold text-slate-900 dark:text-white tracking-tight">
              {faculty?.name || "Faculty of Science and Humanities"} ({faculty?.code || "FSH"})
            </h1>
            <p className="text-sm text-slate-600 dark:text-slate-400 mt-1.5 max-w-2xl leading-relaxed">
              Multi-department academic structure with 2 departments, 6 programs, and 22 sections. Powered by Google OR-Tools CP-SAT conflict-free scheduling engine.
            </p>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              onClick={() => handleGenerateScoped('ALL', null, null, 'All 22 Sections (Faculty-Wide)')}
              disabled={generating}
              className="flex items-center gap-2 px-5 py-2.5 bg-gradient-to-r from-indigo-600 to-purple-600 hover:from-indigo-500 hover:to-purple-500 text-white text-xs font-bold rounded-xl shadow-md shadow-indigo-600/20 transition-all cursor-pointer disabled:opacity-50 active:scale-95"
            >
              {generating ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4 fill-white" />}
              Generate All 22 Sections
            </button>
            <button
              onClick={fetchHierarchy}
              className="p-2.5 bg-white hover:bg-slate-50 dark:bg-slate-800/80 dark:hover:bg-slate-700/80 text-slate-700 dark:text-slate-300 rounded-xl border border-slate-200 dark:border-slate-700 transition-colors shadow-xs cursor-pointer active:scale-95"
              title="Refresh hierarchy"
            >
              <RefreshCw className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Notifications */}
        {genSuccessMsg && (
          <div className="mt-4 p-3.5 bg-emerald-500/15 border border-emerald-500/30 rounded-xl flex items-center gap-2.5 text-emerald-800 dark:text-emerald-300 text-xs font-semibold animate-fade-in">
            <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
            <span>{genSuccessMsg}</span>
          </div>
        )}
        {error && (
          <div className="mt-4 p-3.5 bg-rose-500/15 border border-rose-500/30 rounded-xl flex items-center gap-2.5 text-rose-800 dark:text-rose-300 text-xs font-semibold animate-fade-in">
            <AlertCircle className="w-4 h-4 shrink-0 text-rose-600 dark:text-rose-400" />
            <span>{error}</span>
          </div>
        )}
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        <div className="bg-white dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 flex flex-col justify-between shadow-xs hover:shadow-sm transition-shadow">
          <div className="flex items-center justify-between text-slate-500 dark:text-slate-400 mb-2">
            <span className="text-xs font-semibold uppercase tracking-wider">Faculties</span>
            <Building className="w-4 h-4 text-indigo-500 dark:text-indigo-400" />
          </div>
          <div className="text-2xl font-black text-slate-900 dark:text-white">{summary?.faculties_count || 1}</div>
          <div className="text-[11px] text-indigo-600 dark:text-indigo-400 mt-1 font-bold">FSH Campus</div>
        </div>

        <div className="bg-white dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 flex flex-col justify-between shadow-xs hover:shadow-sm transition-shadow">
          <div className="flex items-center justify-between text-slate-500 dark:text-slate-400 mb-2">
            <span className="text-xs font-semibold uppercase tracking-wider">Departments</span>
            <Layers className="w-4 h-4 text-emerald-500 dark:text-emerald-400" />
          </div>
          <div className="text-2xl font-black text-slate-900 dark:text-white">{summary?.departments_count || 2}</div>
          <div className="text-[11px] text-emerald-600 dark:text-emerald-400 mt-1 font-bold">CA & CS</div>
        </div>

        <div className="bg-white dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 flex flex-col justify-between shadow-xs hover:shadow-sm transition-shadow">
          <div className="flex items-center justify-between text-slate-500 dark:text-slate-400 mb-2">
            <span className="text-xs font-semibold uppercase tracking-wider">Programs</span>
            <BookOpen className="w-4 h-4 text-cyan-500 dark:text-cyan-400" />
          </div>
          <div className="text-2xl font-black text-slate-900 dark:text-white">{summary?.programs_count || 6}</div>
          <div className="text-[11px] text-cyan-600 dark:text-cyan-400 mt-1 font-bold">4 PG + 2 UG</div>
        </div>

        <div className="bg-white dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 flex flex-col justify-between shadow-xs hover:shadow-sm transition-shadow">
          <div className="flex items-center justify-between text-slate-500 dark:text-slate-400 mb-2">
            <span className="text-xs font-semibold uppercase tracking-wider">Total Sections</span>
            <Users className="w-4 h-4 text-purple-500 dark:text-purple-400" />
          </div>
          <div className="text-2xl font-black text-slate-900 dark:text-white">{summary?.sections_count || 22}</div>
          <div className="text-[11px] text-purple-600 dark:text-purple-400 mt-1 font-bold">16 CA + 6 CS</div>
        </div>

        <div className="bg-white dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 flex flex-col justify-between shadow-xs hover:shadow-sm transition-shadow">
          <div className="flex items-center justify-between text-slate-500 dark:text-slate-400 mb-2">
            <span className="text-xs font-semibold uppercase tracking-wider">Classrooms</span>
            <DoorOpen className="w-4 h-4 text-amber-500 dark:text-amber-400" />
          </div>
          <div className="text-2xl font-black text-slate-900 dark:text-white">{summary?.total_classrooms_count || 32}</div>
          <div className="text-[11px] text-amber-600 dark:text-amber-400 mt-1 font-bold">22 Lecture + 10 Labs</div>
        </div>

        <div className="bg-white dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 flex flex-col justify-between shadow-xs hover:shadow-sm transition-shadow">
          <div className="flex items-center justify-between text-slate-500 dark:text-slate-400 mb-2">
            <span className="text-xs font-semibold uppercase tracking-wider">Faculty Members</span>
            <Award className="w-4 h-4 text-rose-500 dark:text-rose-400" />
          </div>
          <div className="text-2xl font-black text-slate-900 dark:text-white">{summary?.total_staff_count || 30}</div>
          <div className="text-[11px] text-rose-600 dark:text-rose-400 mt-1 font-bold">100% Balanced Load</div>
        </div>
      </div>

      {/* Interactive Academic Tree Explorer */}
      <div className="space-y-5">
        {faculty?.departments?.map((dept) => {
          const isDeptExpanded = expandedDepts[dept.id] ?? true;
          const isCS = dept.code === 'CS';
          const themeColor = isCS ? 'cyan' : 'emerald';

          return (
            <div
              key={dept.id}
              className="bg-white dark:bg-slate-900/70 border border-slate-200 dark:border-slate-800 rounded-3xl overflow-hidden shadow-sm"
            >
              {/* Department Header */}
              <div className="p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-slate-50/80 dark:bg-slate-800/40 border-b border-slate-200 dark:border-slate-800">
                <div className="flex items-center gap-3">
                  <button
                    onClick={() => toggleDept(dept.id)}
                    className="p-1 rounded-lg hover:bg-slate-200 dark:hover:bg-slate-700/60 text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white transition-colors cursor-pointer"
                  >
                    {isDeptExpanded ? <ChevronDown className="w-5 h-5" /> : <ChevronRight className="w-5 h-5" />}
                  </button>

                  <div className={`p-2.5 rounded-xl ${
                    isCS 
                      ? 'bg-cyan-500/10 text-cyan-600 dark:text-cyan-400 border border-cyan-500/20' 
                      : 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/20'
                  }`}>
                    <Layers className="w-5 h-5" />
                  </div>

                  <div>
                    <div className="flex items-center gap-2">
                      <h2 className="text-base font-extrabold text-slate-900 dark:text-white tracking-tight">{dept.name}</h2>
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-slate-200 dark:bg-slate-800 border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-300 uppercase">
                        {dept.code}
                      </span>
                    </div>
                    <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                      HOD: <span className="text-slate-900 dark:text-slate-200 font-semibold">{dept.hod_name || 'Dr. Arun Alagappan'}</span> • {dept.programs_count} Programs • {dept.sections_count} Sections • {dept.faculty_count} Faculty
                    </p>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2 pl-9 sm:pl-0">
                  <input
                    type="file"
                    accept=".xlsx,.xls"
                    ref={el => fileInputRefs.current[dept.id] = el}
                    className="hidden"
                    onChange={(e) => handleFileChange(dept.id, dept.name, e)}
                  />

                  {/* Download Dept Template */}
                  <button
                    onClick={() => handleDownloadDeptTemplate(dept.id, dept.code)}
                    className="flex items-center gap-1.5 px-3 py-1.5 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 border border-slate-300 dark:border-slate-700 text-xs font-semibold text-slate-700 dark:text-slate-200 rounded-xl transition-all cursor-pointer shadow-xs active:scale-95"
                    title={`Download ${dept.name} Excel Template`}
                  >
                    <Download className="w-3.5 h-3.5 text-indigo-500 dark:text-indigo-400" />
                    <span>Template</span>
                  </button>

                  {/* Upload Dept Excel */}
                  <button
                    onClick={() => fileInputRefs.current[dept.id]?.click()}
                    disabled={uploadingDept[dept.id]}
                    className="flex items-center gap-1.5 px-3 py-1.5 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 border border-slate-300 dark:border-slate-700 text-xs font-semibold text-slate-700 dark:text-slate-200 rounded-xl transition-all cursor-pointer shadow-xs disabled:opacity-50 active:scale-95"
                    title={`Upload Excel for ${dept.name} without affecting other departments`}
                  >
                    {uploadingDept[dept.id] ? (
                      <RefreshCw className="w-3.5 h-3.5 animate-spin text-blue-500" />
                    ) : (
                      <Upload className="w-3.5 h-3.5 text-blue-500 dark:text-blue-400" />
                    )}
                    <span>{uploadingDept[dept.id] ? 'Uploading...' : 'Upload Dept Excel'}</span>
                  </button>

                  {/* Generate Scoped Timetable */}
                  <button
                    onClick={() => handleGenerateScoped('DEPARTMENT', dept.id, null, dept.name)}
                    disabled={generating}
                    className="flex items-center gap-1.5 px-3.5 py-1.5 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 border border-slate-300 dark:border-slate-700 text-xs font-bold text-slate-700 dark:text-slate-200 rounded-xl transition-all cursor-pointer shadow-xs disabled:opacity-50 active:scale-95"
                  >
                    <Play className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400 fill-emerald-600/20" />
                    <span>Generate ({dept.sections_count} Secs)</span>
                  </button>
                </div>
              </div>

              {/* Programs and Sections List */}
              {isDeptExpanded && (
                <div className="p-4 sm:p-5 space-y-4 bg-slate-50/40 dark:bg-transparent">
                  {dept.programs?.map((prog) => {
                    const isProgExpanded = expandedProgs[prog.id] ?? true;

                    return (
                      <div
                        key={prog.id}
                        className="bg-white dark:bg-slate-950/60 border border-slate-200 dark:border-slate-800/80 rounded-2xl overflow-hidden shadow-xs"
                      >
                        {/* Program Header */}
                        <div className="px-4 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2 bg-slate-100/60 dark:bg-slate-900/40 border-b border-slate-200 dark:border-slate-800/60">
                          <div className="flex items-center gap-2.5">
                            <button
                              onClick={() => toggleProg(prog.id)}
                              className="p-1 rounded hover:bg-slate-200 dark:hover:bg-slate-800 text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white transition-colors cursor-pointer"
                            >
                              {isProgExpanded ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
                            </button>

                            <BookOpen className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />

                            <div>
                              <div className="flex flex-wrap items-center gap-2">
                                <h3 className="text-sm font-bold text-slate-900 dark:text-white">{prog.name}</h3>
                                <span className="text-[10px] px-1.5 py-0.5 rounded bg-cyan-50 dark:bg-cyan-500/10 text-cyan-700 dark:text-cyan-300 font-mono font-bold border border-cyan-200/50 dark:border-cyan-500/20">
                                  {prog.code}
                                </span>
                                <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400 border border-slate-200 dark:border-slate-700 font-medium">
                                  {prog.degree_type} • {prog.duration_semesters} Semesters
                                </span>
                              </div>
                            </div>
                          </div>

                          <div className="flex items-center gap-2 pl-7 sm:pl-0">
                            <span className="text-xs text-slate-500 dark:text-slate-400 font-semibold">
                              {prog.sections_count} {prog.sections_count === 1 ? 'Section' : 'Sections'}
                            </span>
                            <button
                              onClick={() => handleGenerateScoped('PROGRAM', dept.id, prog.id, prog.name)}
                              disabled={generating}
                              className="p-1.5 bg-white dark:bg-slate-800/80 hover:bg-slate-100 dark:hover:bg-slate-700/80 text-cyan-600 dark:text-cyan-400 rounded-lg border border-slate-200 dark:border-slate-700 text-xs transition-all shadow-xs cursor-pointer active:scale-95"
                              title={`Generate timetable for ${prog.name}`}
                            >
                              <Play className="w-3.5 h-3.5 fill-cyan-500/20" />
                            </button>
                          </div>
                        </div>

                        {/* Sections Cards Grid */}
                        {isProgExpanded && (
                          <div className="p-3 sm:p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3 bg-slate-50/50 dark:bg-transparent">
                            {prog.sections?.map((sec) => (
                              <div
                                key={sec.id}
                                className="bg-white dark:bg-slate-900/90 border border-slate-200 dark:border-slate-800/90 rounded-2xl p-3.5 hover:border-indigo-400 dark:hover:border-slate-700 transition-all shadow-xs group"
                              >
                                <div className="flex items-start justify-between gap-2 mb-2">
                                  <h4 className="text-xs font-extrabold text-slate-900 dark:text-white group-hover:text-indigo-600 dark:group-hover:text-indigo-300 transition-colors">
                                    {sec.name}
                                  </h4>
                                  <span className="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded bg-purple-50 dark:bg-purple-500/10 text-purple-700 dark:text-purple-300 border border-purple-200/50 dark:border-purple-500/20">
                                    Sem {sec.semester}
                                  </span>
                                </div>

                                <div className="space-y-1.5 text-[11px] text-slate-600 dark:text-slate-400">
                                  <div className="flex items-center gap-1.5">
                                    <DoorOpen className="w-3.5 h-3.5 text-amber-500 dark:text-amber-400 shrink-0" />
                                    <span>
                                      Room: <strong className="text-slate-800 dark:text-slate-200">{sec.classroom_number || 'TBD'}</strong>
                                      {sec.classroom_building && <span className="text-slate-500 dark:text-slate-400 text-[10px]"> ({sec.classroom_building}, Fl {sec.classroom_floor})</span>}
                                    </span>
                                  </div>

                                  <div className="flex items-center gap-1.5">
                                    <Award className="w-3.5 h-3.5 text-indigo-500 dark:text-indigo-400 shrink-0" />
                                    <span className="truncate">
                                      Advisor: <strong className="text-slate-800 dark:text-slate-200">{sec.class_advisor_name || 'Assigned'}</strong>
                                    </span>
                                  </div>

                                  <div className="flex items-center gap-1.5">
                                    <Users className="w-3.5 h-3.5 text-emerald-500 dark:text-emerald-400 shrink-0" />
                                    <span>Strength: <strong className="text-slate-800 dark:text-slate-200">{sec.strength}</strong> students</span>
                                  </div>
                                </div>

                                <div className="mt-3 pt-2.5 border-t border-slate-100 dark:border-slate-800/80 flex items-center justify-between">
                                  <span className="text-[10px] text-slate-500 dark:text-slate-400">Shift: {sec.shift}</span>
                                  {onNavigateToTimetable && (
                                    <button
                                      onClick={() => onNavigateToTimetable(sec.id)}
                                      className="text-[11px] text-indigo-600 dark:text-indigo-400 hover:text-indigo-800 dark:hover:text-indigo-300 font-bold transition-colors cursor-pointer"
                                    >
                                      View Timetable →
                                    </button>
                                  )}
                                </div>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
