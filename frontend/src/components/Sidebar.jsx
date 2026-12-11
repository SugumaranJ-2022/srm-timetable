import React, { useState, useEffect } from 'react';
import { useAuth } from '../context/AuthContext';
import { getDayOrderInfo } from '../utils/dayOrder';
import {
  LayoutDashboard,
  CalendarRange,
  Users,
  FileText,
  X,
  Clock,
  CalendarDays,
  CalendarCheck,
  Activity,
  UserCheck,
  Building2,
  GraduationCap,
  Layers
} from 'lucide-react';

const Sidebar = ({ activeTab, setActiveTab, isOpen, onClose }) => {
  const { user } = useAuth();
  const [now, setNow] = useState(new Date());

  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

  const todayInfo = getDayOrderInfo(now);
  const todayName = todayInfo.dayOfWeekName;
  const timeStr = now.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: true });
  const dateStr = now.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });
  const isClassDay = todayInfo.isClassDay;

  if (!user) return null;

  const adminMenu = [
    { id: 'dashboard',    label: 'Dashboard',          icon: LayoutDashboard },
    { id: 'hierarchy',    label: 'Academic Hierarchy', icon: Layers },
    { id: 'editor',       label: 'Timetable Editor',    icon: CalendarRange },
    { id: 'crud',         label: 'Resource Registry',   icon: Users },
    { id: 'reports',      label: 'Reports & Export',    icon: FileText },
    { id: 'floormap',     label: 'Campus Floor Map',    icon: Building2 },
    { id: 'live',         label: 'Live Class Tracker',  icon: Activity },
    { id: 'substitution', label: 'Absence Coverage',    icon: UserCheck },
    { id: 'calendar',     label: 'Academic Calendar',   icon: CalendarCheck },
  ];

  const hodMenu = [
    { id: 'dashboard',    label: 'Department Dashboard', icon: LayoutDashboard },
    { id: 'hierarchy',    label: 'Academic Hierarchy', icon: Layers },
    { id: 'editor',       label: 'Timetable Review',    icon: CalendarRange },
    { id: 'substitution', label: 'Absence & Leave Coverage', icon: UserCheck },
    { id: 'reports',      label: 'Department Reports',  icon: FileText },
    { id: 'floormap',     label: 'Campus Floor Map',    icon: Building2 },
    { id: 'live',         label: 'Live Class Tracker',  icon: Activity },
    { id: 'calendar',     label: 'Academic Calendar',   icon: CalendarCheck },
  ];

  const examCoordMenu = [
    { id: 'dashboard',    label: 'Dashboard',           icon: LayoutDashboard },
    { id: 'editor',       label: 'Master Schedule',     icon: CalendarRange },
    { id: 'floormap',     label: 'Hall Locations',      icon: Building2 },
    { id: 'calendar',     label: 'Academic Calendar',   icon: CalendarCheck },
  ];

  const staffMenu = [
    { id: 'dashboard',    label: 'Dashboard',           icon: LayoutDashboard },
    { id: 'timetable',    label: 'My Schedule',          icon: CalendarRange },
    { id: 'substitution', label: 'Leave & Substitution', icon: UserCheck },
    { id: 'floormap',     label: 'Campus Floor Map',     icon: Building2 },
    { id: 'live',         label: 'Live Class Tracker',   icon: Activity },
    { id: 'calendar',     label: 'Academic Calendar',    icon: CalendarCheck },
  ];

  const studentMenu = [
    { id: 'dashboard',    label: 'Dashboard',           icon: LayoutDashboard },
    { id: 'timetable',    label: 'Class Schedule',       icon: CalendarRange },
    { id: 'floormap',     label: 'Campus Floor Map',     icon: Building2 },
    { id: 'live',         label: 'Live Class Tracker',   icon: Activity },
    { id: 'calendar',     label: 'Academic Calendar',    icon: CalendarCheck },
  ];

  const getMenu = () => {
    const role = user.role;
    if (['Admin', 'SuperAdmin', 'AcademicAdmin'].includes(role)) return adminMenu;
    if (role === 'HOD') return hodMenu;
    if (role === 'ExamCoordinator') return examCoordMenu;
    if (role === 'Staff') return staffMenu;
    return studentMenu;
  };

  return (
    <>
      {/* Mobile Drawer Overlay Backdrop */}
      {isOpen && (
        <div
          className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm z-40 lg:hidden transition-opacity duration-300"
          onClick={onClose}
        />
      )}

      <aside className={`w-60 glass-panel h-screen flex flex-col border-r border-slate-200 dark:border-slate-800/80 fixed inset-y-0 left-0 z-50 transform lg:sticky lg:top-0 lg:translate-x-0 transition-transform duration-350 ease-in-out ${isOpen ? 'translate-x-0' : '-translate-x-full'
        }`}>
        {/* Brand Heading */}
        <div className="px-4 py-3.5 border-b border-slate-200 dark:border-slate-800/80 flex items-center justify-between gap-2">
          <div className="flex items-center gap-3">
            <div className="relative shrink-0 w-10 h-10 rounded-xl overflow-hidden border border-brand-500/30 shadow-lg shadow-brand-500/20">
              <img
                src="/timetable_logo.png"
                alt="Timetable Logo"
                className="w-full h-full object-cover"
              />
            </div>
            <div>
              <h1 className="font-extrabold text-base leading-tight text-slate-900 dark:text-white tracking-wide">
                SRM Timetable
              </h1>
              <p className="text-[11px] text-brand-400 font-semibold mt-0.5 tracking-wide">AI-Powered Scheduling</p>
            </div>
          </div>

          {/* Close Menu Button on Mobile/Tablet */}
          <button
            onClick={onClose}
            className="lg:hidden p-1.5 rounded-lg text-slate-500 dark:text-slate-400 hover:bg-slate-200 dark:hover:bg-slate-800"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Menu Items */}
        <nav className="px-3 py-3 space-y-1.5 overflow-y-auto">
          {getMenu().map((item) => {
            const Icon = item.icon;
            const isActive = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => {
                  setActiveTab(item.id);
                  onClose(); // Close sidebar drawer on mobile after clicking
                }}
                className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl transition-all duration-300 group relative overflow-hidden ${isActive
                  ? 'bg-gradient-to-r from-brand-600 to-brand-500 text-white font-semibold shadow-md shadow-brand-600/10'
                  : 'text-slate-650 dark:text-slate-400 hover:bg-slate-200/50 dark:hover:bg-slate-800/40 hover:text-brand-600 dark:hover:text-brand-400 hover:translate-x-1'
                  }`}
              >
                {isActive && (
                  <div className="absolute left-0 top-2.5 bottom-2.5 w-1 bg-white rounded-r-full" />
                )}
                <Icon className={`w-5 h-5 shrink-0 transition-transform duration-300 group-hover:scale-110 ${isActive ? 'text-white' : 'text-slate-500 dark:text-slate-400 group-hover:text-brand-500'
                  }`} />
                <span className="text-[15px] font-medium truncate transition-transform duration-300">{item.label}</span>
              </button>
            );
          })}
        </nav>

        {/* Today's Date & Clock Card */}
        <div className="mx-3 mt-2 mb-3 p-3 rounded-2xl bg-gradient-to-br from-brand-500/10 to-brand-600/5 border border-brand-500/20 dark:border-brand-500/15 shrink-0">
          <div className="flex items-center justify-between mb-1.5">
            <div className="flex items-center gap-1.5">
              <CalendarDays className="w-3.5 h-3.5 text-brand-500" />
              <span className="text-[10px] font-bold text-brand-600 dark:text-brand-400 uppercase tracking-wider">Today</span>
            </div>
            <span className={`flex items-center gap-1 text-[9px] font-bold px-1.5 py-0.5 rounded-full ${
              isClassDay
                ? 'bg-green-500/15 text-green-600 dark:text-green-400 border border-green-500/20'
                : 'bg-amber-500/15 text-amber-600 dark:text-amber-400 border border-amber-500/20'
            }`}>
              <span className={`w-1.5 h-1.5 rounded-full animate-pulse ${
                isClassDay ? 'bg-green-500' : 'bg-amber-500'
              }`} />
              {todayInfo.dayOrderLabel ? `${todayInfo.dayOrderLabel} • Class Day` : (isClassDay ? 'Class Day' : 'Holiday')}
            </span>
          </div>
          <p className="text-sm font-extrabold text-slate-800 dark:text-white">
            {todayName} {todayInfo.dayOrderLabel ? `(${todayInfo.dayOrderLabel} - ${todayInfo.timetableDay})` : ''}
          </p>
          <p className="text-[10px] text-slate-500 dark:text-slate-400 mt-0.5">{dateStr}</p>
          <div className="flex items-center gap-1 mt-2 pt-2 border-t border-brand-500/10">
            <Clock className="w-3 h-3 text-brand-400" />
            <span className="text-[11px] font-bold text-brand-500 dark:text-brand-400 tabular-nums">{timeStr}</span>
          </div>
        </div>
      </aside>
    </>
  );
};

export default Sidebar;
