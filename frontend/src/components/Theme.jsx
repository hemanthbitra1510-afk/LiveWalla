import { useState } from 'react'
import Icon from './Icon'

/* Light / dark theme. The choice is remembered on this device. */

const KEY = 'noris_theme'
const BAR = { light: '#e8eef8', dark: '#070d1d' }   // browser UI colour

function apply(theme) {
  document.documentElement.dataset.theme = theme
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', BAR[theme])
}

/**
 * Call once before the first render so the page never flashes the wrong theme.
 * Dark suits video best, so it is the default until someone picks light.
 */
export function initTheme() {
  let saved = null
  try { saved = localStorage.getItem(KEY) } catch { /* storage blocked */ }
  apply(saved === 'light' ? 'light' : 'dark')
}

export function ThemeToggle() {
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme || 'dark')

  const toggle = () => {
    const next = theme === 'dark' ? 'light' : 'dark'
    apply(next)
    try { localStorage.setItem(KEY, next) } catch { /* storage blocked */ }
    setTheme(next)
  }

  const label = theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'
  return (
    <button type="button" className="icon-btn" onClick={toggle} title={label} aria-label={label}>
      <Icon name={theme === 'dark' ? 'sun' : 'moon'} size={20} />
    </button>
  )
}
