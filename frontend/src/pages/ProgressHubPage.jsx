import React from 'react'
import { BarChart3, AlertTriangle } from 'lucide-react'
import ProgressPage from './ProgressPage'
import WeakTopicsPage from './WeakTopicsPage'

export default function ProgressHubPage({
  activeSubTab = 'overview',
  onChangeSubTab,
  onPracticeWeakTopics,
}) {
  return (
    <div>
      <div className="tabs">
        <button
          type="button"
          className={`tab-btn ${activeSubTab === 'overview' ? 'active' : ''}`}
          onClick={() => onChangeSubTab('overview')}
        >
          <BarChart3 size={15} style={{ verticalAlign: 'middle', marginRight: 6 }} />
          Progress &amp; Power BI Exports
        </button>
        <button
          type="button"
          className={`tab-btn ${activeSubTab === 'weak-topics' ? 'active' : ''}`}
          onClick={() => onChangeSubTab('weak-topics')}
        >
          <AlertTriangle size={15} style={{ verticalAlign: 'middle', marginRight: 6 }} />
          Weak Topics &amp; Spaced Repetition
        </button>
      </div>

      {activeSubTab === 'overview' ? (
        <ProgressPage />
      ) : (
        <WeakTopicsPage onPracticeWeakTopics={onPracticeWeakTopics} />
      )}
    </div>
  )
}
