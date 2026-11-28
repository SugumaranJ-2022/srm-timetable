import React from 'react';
import { ChevronRight, Building, Layers, BookOpen, Users, Compass } from 'lucide-react';

export default function HierarchyNav({
  facultyName = "Faculty of Science and Humanities",
  facultyCode = "FSH",
  departments = [],
  selectedDeptId = null,
  onSelectDept = () => {},
  programs = [],
  selectedProgId = null,
  onSelectProg = () => {},
  sections = [],
  selectedSectionId = null,
  onSelectSection = () => {},
  className = ""
}) {
  const currentDept = departments.find(d => d.id === Number(selectedDeptId));
  const currentProg = programs.find(p => p.id === Number(selectedProgId));
  const currentSection = sections.find(s => s.id === Number(selectedSectionId));

  return (
    <nav className={`flex flex-wrap items-center gap-1.5 px-3 py-2 bg-white/90 dark:bg-slate-900/60 backdrop-blur-md rounded-xl border border-slate-200 dark:border-slate-800 text-xs text-slate-700 dark:text-slate-300 shadow-xs ${className}`}>
      {/* Faculty */}
      <div className="flex items-center gap-1.5 font-bold text-indigo-600 dark:text-indigo-400 shrink-0">
        <Building className="w-3.5 h-3.5 text-indigo-600 dark:text-indigo-400" />
        <span className="hidden sm:inline">{facultyName}</span>
        <span className="sm:hidden">{facultyCode}</span>
      </div>

      <ChevronRight className="w-3.5 h-3.5 text-slate-400 dark:text-slate-500 shrink-0" />

      {/* Department Selector */}
      <div className="flex items-center gap-1 shrink-0">
        <Layers className="w-3 h-3 text-emerald-600 dark:text-emerald-400" />
        <select
          value={selectedDeptId || ''}
          onChange={(e) => onSelectDept(e.target.value ? Number(e.target.value) : null)}
          className="bg-slate-50 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700/80 text-emerald-700 dark:text-emerald-300 font-bold rounded-lg px-2 py-1 text-xs focus:ring-1 focus:ring-emerald-500 focus:outline-none cursor-pointer"
        >
          <option value="">All Departments (2)</option>
          {departments.map((d) => (
            <option key={d.id} value={d.id}>
              {d.name}
            </option>
          ))}
        </select>
      </div>

      {programs.length > 0 && (
        <>
          <ChevronRight className="w-3.5 h-3.5 text-slate-400 dark:text-slate-500 shrink-0" />
          {/* Program Selector */}
          <div className="flex items-center gap-1 shrink-0">
            <BookOpen className="w-3 h-3 text-cyan-600 dark:text-cyan-400" />
            <select
              value={selectedProgId || ''}
              onChange={(e) => onSelectProg(e.target.value ? Number(e.target.value) : null)}
              className="bg-slate-50 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700/80 text-cyan-700 dark:text-cyan-300 font-bold rounded-lg px-2 py-1 text-xs focus:ring-1 focus:ring-cyan-500 focus:outline-none cursor-pointer max-w-[200px] truncate"
            >
              <option value="">All Programs ({programs.length})</option>
              {programs.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </div>
        </>
      )}

      {sections.length > 0 && (
        <>
          <ChevronRight className="w-3.5 h-3.5 text-slate-400 dark:text-slate-500 shrink-0" />
          {/* Section Selector */}
          <div className="flex items-center gap-1 shrink-0">
            <Users className="w-3 h-3 text-purple-600 dark:text-purple-400" />
            <select
              value={selectedSectionId || ''}
              onChange={(e) => onSelectSection(e.target.value ? Number(e.target.value) : null)}
              className="bg-slate-50 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700/80 text-purple-700 dark:text-purple-300 font-bold rounded-lg px-2 py-1 text-xs focus:ring-1 focus:ring-purple-500 focus:outline-none cursor-pointer"
            >
              <option value="">All Sections ({sections.length})</option>
              {sections.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </div>
        </>
      )}
    </nav>
  );
}
