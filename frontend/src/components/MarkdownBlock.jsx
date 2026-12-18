import React from 'react'

function formatInline(text) {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g)
  return parts.map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={idx}>{part.slice(2, -2)}</strong>
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return (
        <code
          key={idx}
          style={{
            background: 'var(--primary-soft)',
            color: 'var(--primary)',
            padding: '1px 6px',
            borderRadius: '5px',
            fontSize: '0.86em',
          }}
        >
          {part.slice(1, -1)}
        </code>
      )
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>
  })
}

export default function MarkdownBlock({ text }) {
  if (!text) return null
  const lines = text.split('\n')
  const elements = []
  let listItems = []

  const flushList = (keyPrefix) => {
    if (listItems.length > 0) {
      elements.push(
        <ul key={`${keyPrefix}-ul`}>
          {listItems.map((item, idx) => (
            <li key={idx}>{formatInline(item)}</li>
          ))}
        </ul>
      )
      listItems = []
    }
  }

  lines.forEach((rawLine, idx) => {
    const line = rawLine.trimEnd()
    const trimmed = line.trim()

    if (!trimmed) {
      flushList(idx)
      return
    }

    if (trimmed.startsWith('- ') || trimmed.startsWith('* ')) {
      listItems.push(trimmed.slice(2))
      return
    }

    flushList(idx)

    if (trimmed.startsWith('## ')) {
      const heading = trimmed.slice(3)
      const isBeyond = heading.toLowerCase().includes('beyond your notes')
      elements.push(
        <h2
          key={idx}
          style={{
            color: isBeyond ? 'var(--warning)' : 'var(--primary)',
            borderBottom: '1px solid var(--border)',
            paddingBottom: '4px',
            marginTop: '14px',
          }}
        >
          {heading}
        </h2>
      )
    } else if (trimmed.startsWith('### ')) {
      elements.push(<h3 key={idx}>{trimmed.slice(4)}</h3>)
    } else if (trimmed.startsWith('# ')) {
      elements.push(<h2 key={idx}>{trimmed.slice(2)}</h2>)
    } else {
      elements.push(<p key={idx}>{formatInline(trimmed)}</p>)
    }
  })

  flushList('end')

  return <div className="md-block">{elements}</div>
}
