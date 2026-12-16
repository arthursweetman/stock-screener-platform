import { initializeApp } from 'firebase/app'
import { getToken, initializeAppCheck, ReCaptchaEnterpriseProvider } from 'firebase/app-check'

const env = import.meta.env
// Local runs pass App Check with a debug token registered in the Firebase console
if (env.DEV) Object.assign(self, { FIREBASE_APPCHECK_DEBUG_TOKEN: env.VITE_APPCHECK_DEBUG_TOKEN })

const appCheck = initializeAppCheck(
  initializeApp({ apiKey: env.VITE_FIREBASE_API_KEY, appId: env.VITE_FIREBASE_APP_ID, projectId: 'stonks-420620' }),
  { provider: new ReCaptchaEnterpriseProvider(env.VITE_RECAPTCHA_SITE_KEY), isTokenAutoRefreshEnabled: true },
)

// Same-origin fetch to /get_* and /chart (Firebase Hosting rewrites in prod, Vite proxy in dev), with an App Check token
export async function apiFetch(path: string, init?: RequestInit) {
  const { token } = await getToken(appCheck)
  return fetch(path, { ...init, headers: { ...init?.headers, 'X-Firebase-AppCheck': token } })
}
