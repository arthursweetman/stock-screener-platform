import { Link, NavLink, Route, Routes } from 'react-router-dom'
import { Dashboard } from './pages/Dashboard'
import { ApiExplorer } from './pages/ApiExplorer'
import { StorageManager } from './pages/StorageManager'

function App() {
  return (
    <div className="min-h-full bg-gray-50 text-gray-900">
      <header className="border-b bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
          <Link to="/" className="text-lg font-semibold">
            Stonks Web
          </Link>
          <nav className="flex items-center gap-6">
            <NavLink
              to="/"
              end
              className={({ isActive }) =>
                `text-sm ${isActive ? 'text-blue-600' : 'text-gray-600 hover:text-gray-900'}`
              }
            >
              Dashboard
            </NavLink>
            <NavLink
              to="/api"
              className={({ isActive }) =>
                `text-sm ${isActive ? 'text-blue-600' : 'text-gray-600 hover:text-gray-900'}`
              }
            >
              API Explorer
            </NavLink>
            <NavLink
              to="/storage"
              className={({ isActive }) =>
                `text-sm ${isActive ? 'text-blue-600' : 'text-gray-600 hover:text-gray-900'}`
              }
            >
              Storage
            </NavLink>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-6">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/api" element={<ApiExplorer />} />
          <Route path="/storage" element={<StorageManager />} />
        </Routes>
      </main>
    </div>
  )
}

export default App
