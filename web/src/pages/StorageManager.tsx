import { useEffect, useState } from 'react'
import { createUploadSignedUrl, listObjects, uploadFileToSignedUrl, type ListedObject } from '../lib/api'

export function StorageManager() {
  const [file, setFile] = useState<File | null>(null)
  const [bucket, setBucket] = useState<string>('')
  const [prefix, setPrefix] = useState<string>('')
  const [objects, setObjects] = useState<ListedObject[]>([])
  const [loading, setLoading] = useState(false)
  const [message, setMessage] = useState<string | null>(null)

  async function handleUpload() {
    if (!file) return
    setLoading(true)
    setMessage(null)
    try {
      const signed = await createUploadSignedUrl({
        fileName: file.name,
        contentType: file.type || 'application/octet-stream',
        bucket: bucket || undefined,
        folder: prefix || undefined,
      })
      await uploadFileToSignedUrl(signed, file)
      setMessage('Upload successful')
      await refreshList()
    } catch (e: any) {
      setMessage(e?.message ?? 'Upload failed')
    } finally {
      setLoading(false)
    }
  }

  async function refreshList() {
    setLoading(true)
    try {
      const data = await listObjects({ bucket: bucket || undefined, prefix: prefix || undefined })
      setObjects(data)
    } catch (e) {
      // ignore
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    refreshList()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return (
    <div className="space-y-6">
      <div className="rounded-lg border bg-white p-4 shadow-sm">
        <div className="mb-3 grid grid-cols-1 gap-3 md:grid-cols-3">
          <input
            type="text"
            placeholder="Bucket (optional)"
            value={bucket}
            onChange={(e) => setBucket(e.target.value)}
            className="rounded border px-3 py-2"
          />
          <input
            type="text"
            placeholder="Folder/prefix (optional)"
            value={prefix}
            onChange={(e) => setPrefix(e.target.value)}
            className="rounded border px-3 py-2"
          />
          <div className="flex items-center gap-3">
            <input
              type="file"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="block w-full text-sm"
            />
            <button
              onClick={handleUpload}
              disabled={!file || loading}
              className="whitespace-nowrap rounded bg-blue-600 px-3 py-2 text-white disabled:opacity-50"
            >
              {loading ? 'Uploading...' : 'Upload'}
            </button>
          </div>
        </div>
        {message && <div className="text-sm text-gray-600">{message}</div>}
      </div>

      <div className="rounded-lg border bg-white p-4 shadow-sm">
        <div className="mb-3 flex items-center justify-between">
          <div className="text-sm font-medium">Objects</div>
          <button
            onClick={refreshList}
            className="rounded border px-2 py-1 text-sm"
            disabled={loading}
          >
            Refresh
          </button>
        </div>
        <div className="overflow-hidden rounded border">
          <table className="min-w-full divide-y">
            <thead className="bg-gray-50">
              <tr className="text-left text-sm">
                <th className="px-3 py-2 font-medium">Name</th>
                <th className="px-3 py-2 font-medium">Size</th>
                <th className="px-3 py-2 font-medium">Updated</th>
                <th className="px-3 py-2 font-medium">Link</th>
              </tr>
            </thead>
            <tbody className="divide-y bg-white">
              {objects.length === 0 ? (
                <tr>
                  <td className="px-3 py-3 text-sm text-gray-500" colSpan={4}>
                    No objects found.
                  </td>
                </tr>
              ) : (
                objects.map((o) => (
                  <tr key={o.name} className="text-sm">
                    <td className="px-3 py-2">{o.name}</td>
                    <td className="px-3 py-2">{o.size ?? '-'}</td>
                    <td className="px-3 py-2">{o.updated ?? '-'}</td>
                    <td className="px-3 py-2">
                      {o.mediaLink ? (
                        <a
                          href={o.mediaLink}
                          target="_blank"
                          rel="noreferrer"
                          className="text-blue-600 hover:underline"
                        >
                          Open
                        </a>
                      ) : (
                        '-'
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}

