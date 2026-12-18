import React from 'react'
import { CheckSquare, Layers } from 'lucide-react'
import QuizPracticePage from './QuizPracticePage'
import FlashcardsPage from './FlashcardsPage'

export default function PracticeHubPage({
  activeSubTab = 'quiz',
  onChangeSubTab,
  preselectedDocId,
  weakTopicsMode,
  onResetWeakMode,
}) {
  return (
    <div>
      <div className="tabs">
        <button
          type="button"
          className={`tab-btn ${activeSubTab === 'quiz' ? 'active' : ''}`}
          onClick={() => onChangeSubTab('quiz')}
        >
          <CheckSquare size={15} style={{ verticalAlign: 'middle', marginRight: 6 }} />
          Quiz Practice (From Your Notes)
        </button>
        <button
          type="button"
          className={`tab-btn ${activeSubTab === 'flashcards' ? 'active' : ''}`}
          onClick={() => onChangeSubTab('flashcards')}
        >
          <Layers size={15} style={{ verticalAlign: 'middle', marginRight: 6 }} />
          Flashcards &amp; Active Recall
        </button>
      </div>

      {activeSubTab === 'quiz' ? (
        <QuizPracticePage
          preselectedDocId={preselectedDocId}
          weakTopicsMode={weakTopicsMode}
          onResetWeakMode={onResetWeakMode}
        />
      ) : (
        <FlashcardsPage preselectedDocId={preselectedDocId} />
      )}
    </div>
  )
}
