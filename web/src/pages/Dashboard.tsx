import { Link } from 'react-router-dom'

export function Dashboard() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Welcome</h1>
        <p className="mt-1 text-sm text-gray-600">
          Use the API Explorer to test your backend endpoints and Storage to upload files to Google
          Cloud Storage via signed URLs.
        </p>
      </div>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Link
          to="/api"
          className="rounded-lg border bg-white p-5 shadow-sm transition hover:shadow-md"
        >
          <h2 className="font-medium">API Explorer</h2>
          <p className="mt-1 text-sm text-gray-600">
            Send GET/POST requests, inspect responses, and test endpoints quickly.
          </p>
        </Link>
        <Link
          to="/storage"
          className="rounded-lg border bg-white p-5 shadow-sm transition hover:shadow-md"
        >
          <h2 className="font-medium">Storage Manager</h2>
          <p className="mt-1 text-sm text-gray-600">
            Upload files using signed URLs and list/download stored objects.
          </p>
        </Link>
      </div>
    </div>
  )
}

