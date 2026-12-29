import React from 'react'
import {
  LayoutDashboard,
  FileText,
  BookOpen,
  MessageSquare,
  CalendarDays,
  CheckSquare,
  BarChart3,
  Settings,
  ShieldCheck,
  GraduationCap,
  Moon,
  Sun,
  LogOut,
} from 'lucide-react'

export const NAV_ITEMS = [
  { id: 'admin', label: 'Admin Dashboard', icon: ShieldCheck, adminOnly: true },
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard, studentOnly: true },
  { id: 'notes', label: 'Notes & AI Studio', icon: FileText, studentOnly: true },
  { id: 'notebook', label: 'Concept Notebook', icon: BookOpen, studentOnly: true },
  { id: 'chat', label: 'Ask Study Buddy', icon: MessageSquare, studentOnly: true },
  { id: 'practice', label: 'Quiz & Flashcards', icon: CheckSquare, studentOnly: true },
  { id: 'progress', label: 'Progress & Weak Topics', icon: BarChart3, studentOnly: true },
  { id: 'planner', label: 'Study Planner', icon: CalendarDays, studentOnly: true },
  { id: 'settings', label: 'Settings', icon: Settings },
]

export default function Sidebar({
  activeTab,
  onSelectTab,
  theme,
  onToggleTheme,
  user,
  onLogout,
  mobileOpen,
  onCloseMobile,
}) {
  return (
    <>
      <div
        className={`sidebar-backdrop ${mobileOpen ? 'open' : ''}`}
        onClick={onCloseMobile}
      />
      <aside className={`sidebar ${mobileOpen ? 'open' : ''}`}>
        <div className="sidebar-brand">
          <div className="brand-icon">
            <GraduationCap size={22} />
          </div>
          <div className="brand-text">
            <h2>StudyBuddy</h2>
            <span style={{ display: 'block', lineHeight: 1.25 }}>
              Smart Student Learning and Academic Management System
            </span>
          </div>
        </div>

        <nav className="sidebar-nav">
          {NAV_ITEMS.filter((item) => (user?.role === 'admin' ? !item.studentOnly : !item.adminOnly)).map((item) => {
            const Icon = item.icon
            return (
              <button
                key={item.id}
                type="button"
                className={`nav-item ${activeTab === item.id ? 'active' : ''}`}
                onClick={() => {
                  onSelectTab(item.id)
                  onCloseMobile()
                }}
              >
                <Icon size={18} />
                <span>{item.label}</span>
              </button>
            )
          })}
        </nav>

        <div className="sidebar-footer">
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
            <div style={{ minWidth: 0 }}>
              <div style={{ fontWeight: 600, fontSize: '0.86rem', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                {user?.name || 'Student'}
              </div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                {user?.role === 'admin' ? 'Administrator' : `Goal: ${user?.daily_study_goal_hours || 2}h / day`}
              </div>
            </div>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={onToggleTheme}
              title={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`}
            >
              {theme === 'light' ? <Moon size={15} /> : <Sun size={15} />}
            </button>
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            style={{ width: '100%' }}
            onClick={onLogout}
          >
            <LogOut size={14} />
            Sign Out
          </button>
        </div>
      </aside>
    </>
  )
}
