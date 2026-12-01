import { useRef, useState } from 'react'
import { API_BASE_URL } from '../config'
import { readJson } from '../utils/http'

const ILOVEPDF_UNLOCK = 'https://www.ilovepdf.com/unlock_pdf'

// Removes the password from a bank statement PDF. Unlocking happens on this app's
// own server and the file isn't stored; iLovePDF is offered as an outside option.
const UnlockPdf = ({ onGoToDashboard }) => {
    const fileInput = useRef(null)
    const [file, setFile] = useState(null)
    const [password, setPassword] = useState('')
    const [working, setWorking] = useState(false)
    const [error, setError] = useState('')
    const [done, setDone] = useState('')

    const handleUnlock = async (event) => {
        event.preventDefault()
        if (!file) return
        setWorking(true)
        setError('')
        setDone('')
        try {
            const formData = new FormData()
            formData.append('file', file)
            formData.append('password', password)
            const response = await fetch(`${API_BASE_URL}/api/v1/unlock-pdf`, { method: 'POST', body: formData })
            if (!response.ok) {
                const data = await readJson(response)
                setError(data.message || 'Could not unlock this PDF.')
                return
            }
            const blob = await response.blob()
            const name = file.name.replace(/\.pdf$/i, '') + '_unlocked.pdf'
            const url = URL.createObjectURL(blob)
            const link = document.createElement('a')
            link.href = url
            link.download = name
            document.body.appendChild(link)
            link.click()
            link.remove()
            URL.revokeObjectURL(url)
            setDone(`Unlocked! "${name}" was downloaded. You can now upload it on the Dashboard.`)
            setPassword('')
        } catch (err) {
            console.error('Unlock failed:', err)
            setError('Could not reach the server. Please try again.')
        } finally {
            setWorking(false)
        }
    }

    return (
        <div className="space-y-6">
            <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
                <h2 className="text-lg font-semibold text-slate-900">Unlock a password-protected PDF</h2>
                <p className="mt-1 text-sm text-slate-500">
                    Banks often lock statement PDFs with a password (usually part of your name, date of birth or customer ID;
                    check the bank's email). Unlock it here and you'll get a copy without the password.
                </p>

                <form onSubmit={handleUnlock} className="mt-5 grid gap-4 sm:max-w-lg">
                    <label className="text-sm font-medium text-slate-700">
                        Statement PDF
                        <input
                            ref={fileInput}
                            type="file"
                            accept=".pdf,application/pdf"
                            onChange={(e) => { setFile(e.target.files?.[0] || null); setError(''); setDone('') }}
                            className="mt-1 block w-full text-sm text-slate-700 file:mr-3 file:rounded-md file:border-0 file:bg-slate-900 file:px-3 file:py-2 file:text-sm file:font-medium file:text-white hover:file:bg-slate-700"
                        />
                    </label>
                    <label className="text-sm font-medium text-slate-700">
                        PDF password
                        <input
                            type="password"
                            value={password}
                            onChange={(e) => setPassword(e.target.value)}
                            placeholder="Password from your bank"
                            autoComplete="off"
                            className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-500 focus:outline-none"
                        />
                    </label>
                    <div>
                        <button
                            type="submit"
                            disabled={!file || working}
                            className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:bg-slate-400"
                        >
                            {working ? 'Unlocking…' : 'Unlock and download'}
                        </button>
                    </div>
                </form>

                {error && <p className="mt-3 text-sm text-red-600">{error}</p>}
                {done && (
                    <div className="mt-4 flex flex-col gap-2 rounded-lg bg-green-50 p-3 text-sm text-green-800 ring-1 ring-green-200 sm:flex-row sm:items-center sm:justify-between">
                        <span>{done}</span>
                        {onGoToDashboard && (
                            <button onClick={onGoToDashboard} className="shrink-0 rounded-md bg-slate-900 px-3 py-1.5 font-medium text-white hover:bg-slate-700">
                                Go to Dashboard
                            </button>
                        )}
                    </div>
                )}

                <p className="mt-4 text-xs text-slate-500">
                    Your file is unlocked by this app's own server and isn't saved anywhere. Tip: you can also skip this step
                    and upload the locked PDF on the Dashboard; it will ask for the password.
                </p>
            </div>

            <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
                <h3 className="text-base font-semibold text-slate-900">Prefer another tool?</h3>
                <p className="mt-1 text-sm text-slate-600">
                    You can also unlock it with iLovePDF's free online tool, then upload the unlocked file here.
                </p>
                <a
                    href={ILOVEPDF_UNLOCK}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="mt-3 inline-block rounded-md border border-slate-300 px-4 py-2 text-sm text-slate-700 hover:border-slate-500"
                >
                    Open iLovePDF Unlock ↗
                </a>
                <p className="mt-3 text-xs text-amber-700">
                    Note: iLovePDF is a third-party website. Your bank statement (account number, address and transactions)
                    would be uploaded to their servers.
                </p>
            </div>
        </div>
    )
}

export default UnlockPdf
