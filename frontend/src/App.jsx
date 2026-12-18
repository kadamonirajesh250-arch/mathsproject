import React, { Suspense, lazy, useEffect, useState } from 'react'
import { Menu, Sparkles } from 'lucide-react'
import { apiRequest, getStoredToken, setStoredToken } from './api/client'
import AuthScreen from './components/AuthScreen'
import Sidebar, { NAV_ITEMS } from './components/Sidebar'

const DashboardPage = lazy(() => import('./pages/DashboardPage'))
const NotesLibraryPage = lazy(() => import('./pages/NotesLibraryPage'))
const AskBuddyPage = lazy(() => import('./pages/AskBuddyPage'))
const StudyPlannerPage = lazy(() => import('./pages/StudyPlannerPage'))
const PracticeHubPage = lazy(() => import('./pages/PracticeHubPage'))
const ProgressHubPage = lazy(() => import('./pages/ProgressHubPage'))
const SettingsPage = lazy(() => import('./pages/SettingsPage'))
const AdminPage = lazy(() => import('./pages/AdminPage'))

export default function App() {
  const [user, setUser] = useState(null)
  const [checkingAuth, setCheckingAuth] = useState(true)
  const [isAdminRoute, setIsAdminRoute] = useState(() =>
    typeof window !== 'undefined' && window.location.pathname.startsWith('/admin')
  )
  const [activeTab, setActiveTab] = useState(() =>
    typeof window !== 'undefined' && window.location.pathname.startsWith('/admin') ? 'admin' : 'dashboard'
  )
  const [notesSubTab, setNotesSubTab] = useState('library') // library | search-create | summarizer
  const [practiceSubTab, setPracticeSubTab] = useState('quiz') // quiz | flashcards
  const [progressSubTab, setProgressSubTab] = useState('overview') // overview | weak-topics

  const [theme, setTheme] = useState(() => localStorage.getItem('study_buddy_theme') || 'light')
  const [mobileOpen, setMobileOpen] = useState(false)
  const [preselectedDocId, setPreselectedDocId] = useState(null)
  const [weakQuizTrigger, setWeakQuizTrigger] = useState(false)

  useEffect(() => {
    const onPopState = () => {
      const adminPath = window.location.pathname.startsWith('/admin')
      setIsAdminRoute(adminPath)
      if (adminPath) setActiveTab('admin')
    }
    window.addEventListener('popstate', onPopState)
    return () => window.removeEventListener('popstate', onPopState)
  }, [])

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme)
    localStorage.setItem('study_buddy_theme', theme)
  }, [theme])

  useEffect(() => {
    const token = getStoredToken()
    if (!token) {
      setCheckingAuth(false)
      return
    }
    apiRequest('/api/auth/me')
      .then((res) => {
        setUser(res.user)
        if (res.user?.role === 'admin') {
          setActiveTab('admin')
        }
        if (res.user?.preferred_theme) {
          setTheme(res.user.preferred_theme)
        }
      })
      .catch(() => {
        setStoredToken('')
        setUser(null)
      })
      .finally(() => setCheckingAuth(false))
  }, [])

  const navigateTo = (target) => {
    if (target === 'summarizer') {
      setNotesSubTab('summarizer')
      setActiveTab('notes')
      return
    }
    if (target === 'search-create') {
      setNotesSubTab('search-create')
      setActiveTab('notes')
      return
    }
    if (target === 'quiz') {
      setPracticeSubTab('quiz')
      setActiveTab('practice')
      return
    }
    if (target === 'flashcards') {
      setPracticeSubTab('flashcards')
      setActiveTab('practice')
      return
    }
    if (target === 'weak-topics') {
      setProgressSubTab('weak-topics')
      setActiveTab('progress')
      return
    }
    setActiveTab(target)
  }

  const handleToggleTheme = async () => {
    const next = theme === 'light' ? 'dark' : 'light'
    setTheme(next)
    if (user) {
      try {
        const res = await apiRequest('/api/auth/settings', {
          method: 'PUT',
          body: JSON.stringify({ preferred_theme: next }),
        })
        setUser(res.user)
      } catch {
        // Ignore if offline
      }
    }
  }

  const handleLogout = async () => {
    try {
      await apiRequest('/api/auth/logout', { method: 'POST' })
    } catch {
      // Ignore
    }
    setStoredToken('')
    setUser(null)
    setActiveTab('dashboard')
  }

  const handlePracticeWeakTopics = () => {
    setWeakQuizTrigger(true)
    setPracticeSubTab('quiz')
    setActiveTab('practice')
  }

  if (checkingAuth) {
    return (
      <div className="auth-wrapper">
        <div className="card">Loading Study Buddy...</div>
      </div>
    )
  }

  if (!user) {
    return (
      <AuthScreen
        isAdminPortal={isAdminRoute}
        onAuthenticated={(u) => {
          setUser(u)
          setActiveTab(u?.role === 'admin' ? 'admin' : 'dashboard')
          if (u?.preferred_theme) setTheme(u.preferred_theme)
        }}
      />
    )
  }

  if (isAdminRoute && user.role !== 'admin') {
    return (
      <div className="auth-wrapper">
        <div className="auth-card" style={{ textAlign: 'center' }}>
          <h2 style={{ marginBottom: 8 }}>Administrator Access Required</h2>
          <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem', marginBottom: 18 }}>
            You are currently signed in as student <strong>@{user.username}</strong>. Sign out to log in with an administrator account.
          </p>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <button type="button" className="btn btn-primary" onClick={handleLogout}>
              Sign Out &amp; Sign In as Admin
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => {
                window.history.pushState({}, '', '/')
                setIsAdminRoute(false)
                setActiveTab('dashboard')
              }}
            >
              Return to Student App
            </button>
          </div>
        </div>
      </div>
    )
  }

  const currentNav = NAV_ITEMS.find((n) => n.id === activeTab) || NAV_ITEMS[0]

  return (
    <div className="app-shell">
      <Sidebar
        activeTab={activeTab}
        onSelectTab={navigateTo}
        theme={theme}
        onToggleTheme={handleToggleTheme}
        user={user}
        onLogout={handleLogout}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />

      <main className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="mobile-menu-btn"
              onClick={() => setMobileOpen(true)}
              aria-label="Open menu"
            >
              <Menu size={20} />
            </button>
            <div>
              <h1 style={{ fontSize: '1.2rem', fontWeight: 700 }}>{currentNav.label}</h1>
              <span style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                Welcome back, {user.name}
              </span>
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <span className={`badge ${user.gemini_configured ? 'badge-success' : 'badge-warning'}`}>
              <Sparkles size={13} />
              {user.gemini_configured ? 'Gemini AI Active' : 'Offline Note Mode'}
            </span>
          </div>
        </header>

        <div className="page-content page-fade" key={activeTab}>
          <Suspense fallback={<div className="card">Loading workspace...</div>}>
            {activeTab === 'admin' && user?.role === 'admin' && <AdminPage />}
            {activeTab === 'dashboard' && (
              <DashboardPage
                onNavigate={navigateTo}
                onPracticeWeakTopics={handlePracticeWeakTopics}
              />
            )}
            {activeTab === 'notes' && (
              <NotesLibraryPage
                activeSubTab={notesSubTab}
                onChangeSubTab={setNotesSubTab}
                preselectedDocId={preselectedDocId}
                onSelectDocForSummarizer={(docId) => {
                  setPreselectedDocId(docId)
                  setNotesSubTab('summarizer')
                }}
                onQuizDocument={(docId) => {
                  setPreselectedDocId(docId)
                  setPracticeSubTab('quiz')
                  setActiveTab('practice')
                }}
              />
            )}
            {activeTab === 'chat' && <AskBuddyPage />}
            {activeTab === 'practice' && (
              <PracticeHubPage
                activeSubTab={practiceSubTab}
                onChangeSubTab={setPracticeSubTab}
                preselectedDocId={preselectedDocId}
                weakTopicsMode={weakQuizTrigger}
                onResetWeakMode={() => setWeakQuizTrigger(false)}
              />
            )}
            {activeTab === 'progress' && (
              <ProgressHubPage
                activeSubTab={progressSubTab}
                onChangeSubTab={setProgressSubTab}
                onPracticeWeakTopics={handlePracticeWeakTopics}
              />
            )}
            {activeTab === 'planner' && <StudyPlannerPage />}
            {activeTab === 'settings' && (
              <SettingsPage
                user={user}
                onUserUpdated={setUser}
                theme={theme}
                onToggleTheme={handleToggleTheme}
                onLogout={handleLogout}
                onNavigate={navigateTo}
              />
            )}
          </Suspense>
        </div>
      </main>
    </div>
  )
}
