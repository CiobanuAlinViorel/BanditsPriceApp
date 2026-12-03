import { lazy, Suspense, useEffect, useState } from 'react'
import Shop from './pages/Shop.jsx'

// Loaded on demand: the charts library is only needed here, so phones opening the shop download much less.
const Admin = lazy(() => import('./pages/Admin.jsx'))

const TABS = { shop: 'Shop', admin: 'Admin' }
const tabFromHash = () => {
  const key = window.location.hash.replace('#/', '')
  return key in TABS ? key : 'shop'
}

export default function App() {
  const [tab, setTab] = useState(tabFromHash)

  useEffect(() => {
    const onHashChange = () => {
      setTab(tabFromHash())
      window.scrollTo({ top: 0, behavior: 'instant' })
    }
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])

  return (
    <>
      <header className="topbar">
        <div className="topbar-inner">
          <a className="brand" href="#/shop">
            <img src="/favicon.svg" alt="" width="30" height="30" />
            <span className="brand-name">Bandit Gift Shop</span>
            <span className="brand-tagline">dynamic pricing with multi-armed bandits</span>
          </a>
          <nav className="tabs" aria-label="Pages">
            {Object.entries(TABS).map(([key, label]) => (
              <a key={key} href={`#/${key}`} className={tab === key ? 'active' : ''} aria-current={tab === key ? 'page' : undefined}>
                {label}
              </a>
            ))}
          </nav>
        </div>
      </header>
      <main>
        {tab === 'shop' ? (
          <Shop />
        ) : (
          <Suspense fallback={<p className="muted intro">Loading the admin panel…</p>}>
            <Admin />
          </Suspense>
        )}
      </main>
    </>
  )
}
