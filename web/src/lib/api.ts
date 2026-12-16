export type HttpMethod = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'

export interface ApiClientOptions {
  baseUrl?: string
  getToken?: () => string | null
}

const defaultGetToken = () => {
  try {
    return localStorage.getItem('authToken')
  } catch {
    return null
  }
}

const DEFAULT_TIMEOUT_MS = 30_000

export class ApiClient {
  private readonly baseUrl: string
  private readonly getToken: () => string | null

  constructor(options?: ApiClientOptions) {
    this.baseUrl = options?.baseUrl ?? import.meta.env.VITE_API_BASE_URL ?? ''
    this.getToken = options?.getToken ?? defaultGetToken
  }

  private buildUrl(path: string) {
    if (/^https?:/i.test(path)) return path
    const trimmedBase = this.baseUrl.replace(/\/+$/, '')
    const trimmedPath = path.replace(/^\/+/, '')
    return `${trimmedBase}/${trimmedPath}`
  }

  async request<T = unknown>(
    path: string,
    options: {
      method?: HttpMethod
      headers?: Record<string, string>
      body?: unknown
      signal?: AbortSignal
      timeoutMs?: number
    } = {},
  ): Promise<{ data: T; status: number; headers: Headers }> {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), options.timeoutMs ?? DEFAULT_TIMEOUT_MS)

    const headers: Record<string, string> = {
      Accept: 'application/json',
      ...(options.body ? { 'Content-Type': 'application/json' } : {}),
      ...options.headers,
    }

    const token = this.getToken()
    if (token) headers.Authorization = `Bearer ${token}`

    const res = await fetch(this.buildUrl(path), {
      method: options.method ?? 'GET',
      headers,
      body: options.body != null ? JSON.stringify(options.body) : undefined,
      signal: options.signal ?? controller.signal,
      credentials: 'include',
    }).finally(() => clearTimeout(timer))

    const contentType = res.headers.get('content-type') ?? ''
    const isJson = contentType.includes('application/json')
    const data = (isJson ? await res.json().catch(() => ({})) : await res.text()) as T

    if (!res.ok) {
      const error = new Error(`Request failed: ${res.status}`)
      ;(error as any).status = res.status
      ;(error as any).data = data
      throw error
    }

    return { data, status: res.status, headers: res.headers }
  }

  get<T = unknown>(path: string, headers?: Record<string, string>) {
    return this.request<T>(path, { method: 'GET', headers })
  }
  post<T = unknown>(path: string, body?: unknown, headers?: Record<string, string>) {
    return this.request<T>(path, { method: 'POST', body, headers })
  }
  put<T = unknown>(path: string, body?: unknown, headers?: Record<string, string>) {
    return this.request<T>(path, { method: 'PUT', body, headers })
  }
  patch<T = unknown>(path: string, body?: unknown, headers?: Record<string, string>) {
    return this.request<T>(path, { method: 'PATCH', body, headers })
  }
  delete<T = unknown>(path: string, headers?: Record<string, string>) {
    return this.request<T>(path, { method: 'DELETE', headers })
  }
}

export const api = new ApiClient()

// Storage helpers (assumes your backend issues signed URLs)
export interface SignedUrlResponse {
  url: string
  method?: HttpMethod
  headers?: Record<string, string>
  objectName?: string
}

export async function createUploadSignedUrl(input: {
  fileName: string
  contentType: string
  bucket?: string
  folder?: string
}): Promise<SignedUrlResponse> {
  const res = await api.post<SignedUrlResponse>('/storage/signed-url', input)
  return res.data
}

export async function uploadFileToSignedUrl(
  signed: SignedUrlResponse,
  file: File,
): Promise<Response> {
  const method = signed.method ?? 'PUT'
  return fetch(signed.url, {
    method,
    headers: {
      'Content-Type': file.type,
      ...(signed.headers ?? {}),
    },
    body: file,
  }).then((res) => {
    if (!res.ok) throw new Error(`Upload failed: ${res.status}`)
    return res
  })
}

export interface ListedObject {
  name: string
  size?: number
  updated?: string
  mediaLink?: string
}

export async function listObjects(params?: {
  bucket?: string
  prefix?: string
}): Promise<ListedObject[]> {
  const res = await api.get<ListedObject[]>(
    `/storage/list${params?.bucket || params?.prefix ? `?${new URLSearchParams(params as any)}` : ''}`,
  )
  return res.data
}

