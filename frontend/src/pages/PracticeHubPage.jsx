import React, { useState } from 'react'
import { CheckSquare, Layers, History } from 'lucide-react'
import QuizPracticePage from './QuizPracticePage'
import QuizHistoryPage from './QuizHistoryPage'
import FlashcardsPage from './FlashcardsPage'

export default function PracticeHubPage({
  activeSubTab = 'quiz',
  onChangeSubTab,
  preselectedDocId,
  weakTopicsMode,
  onResetWeakMode,
}) {
  const [retakeQuizId, setRetakeQuizId] = useState(null)

  const handleRetake = (quizId) => {
    setRetakeQuizId(quizId)
    onChangeSubTab('quiz')
  }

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
          className={`tab-btn ${activeSubTab === 'history' ? 'active' : ''}`}
          onClick={() => onChangeSubTab('history')}
        >
          <History size={15} style={{ verticalAlign: 'middle', marginRight: 6 }} />
          Quiz History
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
          retakeQuizId={retakeQuizId}
          onClearRetake={() => setRetakeQuizId(null)}
          onOpenHistory={() => onChangeSubTab('history')}
        />
      ) : activeSubTab === 'history' ? (
        <QuizHistoryPage
          onRetakeQuiz={handleRetake}
          onStartNewQuiz={() => onChangeSubTab('quiz')}
        />
      ) : (
        <FlashcardsPage preselectedDocId={preselectedDocId} />
      )}
    </div>
  )
}
