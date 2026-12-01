import { useEffect, useMemo, useRef, useState } from 'react'
import { API_BASE_URL } from '../config'

const API = `${API_BASE_URL}/api/v1`

const SOURCE_LABELS = {
    your_rule: { text: 'Your rule', className: 'bg-indigo-50 text-indigo-700 ring-indigo-200' },
    rule: { text: 'Rule', className: 'bg-slate-100 text-slate-600 ring-slate-200' },
    ai: { text: 'AI guess', className: 'bg-amber-50 text-amber-700 ring-amber-200' },
    credit: { text: 'Credit', className: 'bg-green-50 text-green-700 ring-green-200' },
    person: { text: 'Person · you decide', className: 'bg-violet-50 text-violet-700 ring-violet-200' },
    none: { text: 'Needs review', className: 'bg-red-50 text-red-700 ring-red-200' },
}

const formatINR = (value) =>
    value.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

const formatDate = (iso) =>
    new Date(`${iso}T00:00:00`).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' })

// Without `token` (guest mode) nothing is saved: "See analysis" hands the reviewed
// rows to `onAnalyze` instead.
const StatementImport = ({ token, onImported, onAnalyze, onSignIn, onSignUp, refreshTrigger = 0 }) => {
    const fileInput = useRef(null)
    const addFileInput = useRef(null)
    const [files, setFiles] = useState([])
    const [fileStatus, setFileStatus] = useState([])
    const [passwords, setPasswords] = useState({})
    const [loading, setLoading] = useState(false)
    const [saving, setSaving] = useState(false)
    const [error, setError] = useState('')
    const [success, setSuccess] = useState('')
    const [rows, setRows] = useState([])
    const [categories, setCategories] = useState([])
    const [colors, setColors] = useState({})
    const [filter, setFilter] = useState('all')

    // A category added elsewhere on the page (while reviewing) joins the dropdown.
    useEffect(() => {
        if (!token || refreshTrigger === 0) return undefined
        let cancelled = false
        const load = async () => {
            try {
                const response = await fetch(`${API}/categories`, { headers: { Authorization: `Bearer ${token}` } })
                if (!response.ok) return
                const data = await response.json()
                if (cancelled) return
                const extra = data.categories || []
                setCategories((prev) => (prev.length
                    ? [...prev, ...extra.map((c) => c.name).filter((name) => !prev.includes(name))]
                    : prev))
                setColors((prev) => ({ ...Object.fromEntries(extra.map((c) => [c.name, c.color])), ...prev }))
            } catch (err) {
                console.error('Refreshing categories failed:', err)
            }
        }
        load()
        return () => { cancelled = true }
    }, [token, refreshTrigger])

    const reset = () => {
        setFiles([])
        setFileStatus([])
        setPasswords({})
        setRows([])
        setFilter('all')
        if (fileInput.current) fileInput.current.value = ''
        if (addFileInput.current) addFileInput.current.value = ''
    }

    // Sends every selected statement (with any passwords typed so far) and
    // shows one combined preview.
    const requestPreview = async (selectedFiles, filePasswords = {}) => {
        // Vercel rejects request bodies over 4.5 MB.
        const totalMB = selectedFiles.reduce((sum, f) => sum + f.size, 0) / (1024 * 1024)
        if (import.meta.env.PROD && totalMB > 4.3) {
            setFileStatus([])
            setRows([])
            setError(`These files add up to ${totalMB.toFixed(1)} MB; the limit is about 4 MB per upload. ` +
                'Remove a file and upload it separately.')
            return
        }
        const formData = new FormData()
        selectedFiles.forEach((f, index) => {
            formData.append('files', f)
            if (filePasswords[index]) formData.append(`password_${index}`, filePasswords[index])
        })

        setLoading(true)
        setError('')
        setSuccess('')
        try {
            const response = await fetch(`${API}/transactions/preview`, {
                method: 'POST',
                headers: token ? { Authorization: `Bearer ${token}` } : {},
                body: formData,
            })
            const data = await response.json()
            setFileStatus(data.files || [])
            if (!response.ok) {
                setRows([])
                if (!data.files?.length) setError(data.message || 'Could not read this statement')
                return
            }
            setCategories(data.categories)
            setColors(data.colors)
            setRows(data.transactions.map((t) => ({ ...t, include: !t.duplicate, edited: false })))
            if (data.model_error) {
                setError('The AI model could not run, so unmatched transactions were set to Other. ' +
                    'You can still fix them below.')
            }
        } catch (err) {
            console.error('Statement preview failed:', err)
            setError('Network error while reading the statement. Is the backend running?')
        } finally {
            setLoading(false)
        }
    }

    const hasEdits = rows.some((r) => r.edited)
    const confirmLosingEdits = () =>
        !hasEdits || window.confirm('Re-reading the statements will undo the category changes you made. Continue?')

    const handleAddFiles = (event) => {
        const added = Array.from(event.target.files || [])
        event.target.value = ''
        if (!added.length || !confirmLosingEdits()) return
        const next = [...files, ...added].slice(0, 6)
        setFiles(next)
        requestPreview(next, passwords)
    }

    const removeFile = (index) => {
        if (!confirmLosingEdits()) return
        const next = files.filter((_, i) => i !== index)
        // Passwords are keyed by position, so shift the later ones down.
        const nextPasswords = {}
        Object.entries(passwords).forEach(([i, pw]) => {
            const n = Number(i)
            if (n < index) nextPasswords[n] = pw
            if (n > index) nextPasswords[n - 1] = pw
        })
        setFiles(next)
        setPasswords(nextPasswords)
        if (next.length) requestPreview(next, nextPasswords)
        else reset()
    }

    const handleUnlock = (event, index) => {
        event.preventDefault()
        if (passwords[index] && confirmLosingEdits()) requestPreview(files, passwords)
    }

    const handleFileChange = (event) => {
        const selected = Array.from(event.target.files || []).slice(0, 6)
        if (!selected.length) return
        reset()
        setFiles(selected)
        requestPreview(selected)
    }

    // Changing one row also updates other rows from the same merchant that
    // you haven't edited by hand.
    const changeCategory = (id, category) => {
        setRows((prev) => {
            const target = prev.find((r) => r.id === id)
            return prev.map((r) => {
                if (r.id === id) return { ...r, category, edited: true }
                if (target && r.rule_key === target.rule_key && !r.edited && r.type === target.type) {
                    return { ...r, category }
                }
                return r
            })
        })
    }

    const toggleRow = (id) =>
        setRows((prev) => prev.map((r) => (r.id === id ? { ...r, include: !r.include } : r)))

    const stats = useMemo(() => {
        const included = rows.filter((r) => r.include)
        const corrections = new Set(
            included.filter((r) => r.category !== r.suggested_category).map((r) => r.rule_key)
        )
        return {
            included: included.length,
            spent: included.filter((r) => r.type === 'expense').reduce((s, r) => s + r.amount, 0),
            received: included.filter((r) => r.type === 'income').reduce((s, r) => s + r.amount, 0),
            review: rows.filter((r) => r.source === 'none').length,
            ai: rows.filter((r) => r.source === 'ai').length,
            people: rows.filter((r) => r.source === 'person').length,
            duplicates: rows.filter((r) => r.duplicate).length,
            corrections: corrections.size,
        }
    }, [rows])

    const visibleRows = rows.filter((r) => {
        // Keep rows visible after you pick a category, so the list doesn't jump.
        if (filter === 'review') return ['none', 'ai', 'person'].includes(r.source)
        if (filter === 'duplicates') return r.duplicate
        return true
    })

    const allVisibleIncluded = visibleRows.length > 0 && visibleRows.every((r) => r.include)
    const toggleAllVisible = () => {
        const ids = new Set(visibleRows.map((r) => r.id))
        setRows((prev) => prev.map((r) => (ids.has(r.id) ? { ...r, include: !allVisibleIncluded } : r)))
    }

    const handleSave = async () => {
        const toSave = rows.filter((r) => r.include)
        if (toSave.length === 0) return
        if (!token) {
            // Guest: show the analysis without saving anything.
            onAnalyze?.({ rows: toSave, files: files.map((f) => f.name), colors })
            reset()
            return
        }
        setSaving(true)
        setError('')
        try {
            const response = await fetch(`${API}/transactions/confirm`, {
                method: 'POST',
                headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
                body: JSON.stringify({ transactions: toSave }),
            })
            const data = await response.json()
            if (!response.ok) {
                setError(data.message || 'Could not save transactions')
                return
            }
            const learned = data.rules_learned
                ? ` Learned ${data.rules_learned} new rule${data.rules_learned === 1 ? '' : 's'} for next time.`
                : ''
            setSuccess(`Saved ${data.imported} transactions.${learned}`)
            reset()
            onImported?.(data.import_id)
        } catch (err) {
            console.error('Saving statement failed:', err)
            setError('Network error while saving transactions')
        } finally {
            setSaving(false)
        }
    }

    const hasPreview = rows.length > 0

    return (
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6 mb-6">
            <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
                <div>
                    <h2 className="text-lg font-semibold text-slate-900">Import bank statement</h2>
                    <p className="text-sm text-slate-500">
                        Upload one or more PDF, Excel or CSV statements — for example HDFC, ICICI and SBI for the
                        same month. Each transaction is categorized automatically; review and fix anything before saving.
                    </p>
                </div>
                {!files.length && (
                    <label className={`inline-flex shrink-0 items-center justify-center rounded-md px-4 py-2 text-sm font-medium text-white ${loading ? 'bg-slate-400 cursor-wait' : 'bg-slate-900 hover:bg-slate-700 cursor-pointer'}`}>
                        <input
                            ref={fileInput}
                            type="file"
                            accept=".pdf,.xlsx,.xlsm,.csv"
                            multiple
                            onChange={handleFileChange}
                            disabled={loading}
                            className="hidden"
                        />
                        {loading ? 'Reading statements…' : 'Choose statements'}
                    </label>
                )}
            </div>

            {!hasPreview && (
                <p className="mt-3 rounded-md bg-slate-50 px-3 py-2 text-sm text-slate-600 ring-1 ring-slate-200">
                    <span className="font-medium text-slate-800">Tip:</span> upload an <span className="font-medium">unlocked</span> PDF.
                    Or upload a locked one and type its password when asked. Need to unlock a PDF first?{' '}
                    <a href="#unlock" className="font-medium text-indigo-700 underline hover:text-indigo-900">Use the Unlock PDF tab</a>.
                </p>
            )}

            {loading && (
                <p className="mt-3 text-sm text-slate-500">
                    Reading and categorizing transactions. The first upload after starting the app can take up to a minute while the AI model loads.
                </p>
            )}

            {files.length > 0 && (
                <div className="mt-4 rounded-lg border border-slate-200 divide-y divide-slate-100">
                    {files.map((f, index) => {
                        const status = fileStatus[index]
                        return (
                            <div key={`${f.name}-${index}`} className="flex flex-col gap-2 px-3 py-2 sm:flex-row sm:items-center">
                                <div className="flex-1 min-w-0">
                                    <p className="truncate text-sm font-medium text-slate-900">{f.name}</p>
                                    {loading && <p className="text-xs text-slate-500">Reading…</p>}
                                    {!loading && status?.status === 'ok' && (
                                        <p className="text-xs text-green-700">✓ {status.count} transactions</p>
                                    )}
                                    {!loading && status?.status === 'error' && (
                                        <p className="text-xs text-red-600">{status.message}</p>
                                    )}
                                    {!loading && status?.status === 'password_required' && (
                                        <p className="text-xs text-amber-700">
                                            🔒 {status.message} Banks usually use part of your name, date of birth or customer ID.
                                        </p>
                                    )}
                                </div>
                                {!loading && status?.status === 'password_required' && (
                                    <form onSubmit={(e) => handleUnlock(e, index)} className="flex gap-2">
                                        <input
                                            type="password"
                                            value={passwords[index] || ''}
                                            onChange={(e) => setPasswords((prev) => ({ ...prev, [index]: e.target.value }))}
                                            placeholder="PDF password"
                                            className="w-36 rounded-md border border-slate-300 px-2 py-1 text-sm focus:border-slate-500 focus:outline-none"
                                        />
                                        <button type="submit" className="rounded-md bg-slate-900 px-3 py-1 text-sm font-medium text-white hover:bg-slate-700">
                                            Unlock
                                        </button>
                                    </form>
                                )}
                                <button
                                    onClick={() => removeFile(index)}
                                    disabled={loading || saving}
                                    className="self-start text-xs text-slate-500 hover:text-red-600 sm:self-center"
                                    aria-label={`Remove ${f.name}`}
                                >
                                    Remove
                                </button>
                            </div>
                        )
                    })}
                    <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
                        <label className={`text-sm font-medium ${loading || files.length >= 6 ? 'text-slate-400' : 'cursor-pointer text-indigo-700 hover:text-indigo-900'}`}>
                            <input
                                ref={addFileInput}
                                type="file"
                                accept=".pdf,.xlsx,.xlsm,.csv"
                                multiple
                                onChange={handleAddFiles}
                                disabled={loading || files.length >= 6}
                                className="hidden"
                            />
                            + Add another statement
                        </label>
                        {!hasPreview && !loading && (
                            <button onClick={reset} className="text-sm text-slate-500 hover:text-slate-800">Cancel</button>
                        )}
                    </div>
                </div>
            )}

            {!token && (
                <div role="note" className="mt-4 flex flex-col gap-3 rounded-lg bg-amber-50 p-3 text-sm text-amber-900 ring-1 ring-amber-200 sm:flex-row sm:items-center sm:justify-between">
                    <p>
                        <span className="font-semibold">You're not signed in</span>, so this analysis won't be saved and
                        there will be no history of it. It stays in this browser tab only.
                        {files.length > 0 && ' You can finish reviewing, then create an account from the analysis to save it.'}
                    </p>
                    {files.length === 0 && (onSignUp || onSignIn) && (
                        <div className="flex shrink-0 gap-2">
                            {onSignUp && (
                                <button onClick={onSignUp} className="rounded-md bg-slate-900 px-3 py-1.5 font-medium text-white hover:bg-slate-700">
                                    Create account
                                </button>
                            )}
                            {onSignIn && (
                                <button onClick={onSignIn} className="rounded-md border border-amber-300 bg-white px-3 py-1.5 hover:border-amber-500">
                                    Sign in
                                </button>
                            )}
                        </div>
                    )}
                </div>
            )}

            {error && <p className="mt-3 text-sm text-red-600">{error}</p>}
            {success && <p className="mt-3 text-sm text-green-600">{success}</p>}

            {hasPreview && (
                <div className="mt-5">
                    <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
                        <div className="rounded-lg bg-slate-50 p-3">
                            <p className="text-xs text-slate-500">Transactions selected</p>
                            <p className="text-lg font-semibold">{stats.included} <span className="text-sm font-normal text-slate-500">of {rows.length}</span></p>
                        </div>
                        <div className="rounded-lg bg-slate-50 p-3">
                            <p className="text-xs text-slate-500">Money out</p>
                            <p className="text-lg font-semibold text-red-600">₹{formatINR(stats.spent)}</p>
                        </div>
                        <div className="rounded-lg bg-slate-50 p-3">
                            <p className="text-xs text-slate-500">Money in</p>
                            <p className="text-lg font-semibold text-green-600">₹{formatINR(stats.received)}</p>
                        </div>
                        <div className="rounded-lg bg-slate-50 p-3">
                            <p className="text-xs text-slate-500">To check</p>
                            <p className="text-lg font-semibold">
                                {stats.review + stats.ai + stats.people}
                                <span className="text-sm font-normal text-slate-500"> ({stats.people} people, {stats.review} unknown, {stats.ai} AI)</span>
                            </p>
                        </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 mb-3">
                        {[
                            ['all', `All (${rows.length})`],
                            ['review', `To check (${stats.review + stats.ai + stats.people})`],
                            ...(stats.duplicates ? [['duplicates', `Duplicates (${stats.duplicates})`]] : []),
                        ].map(([key, label]) => (
                            <button
                                key={key}
                                onClick={() => setFilter(key)}
                                className={`rounded-full px-3 py-1 text-sm ${filter === key ? 'bg-slate-900 text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200'}`}
                            >
                                {label}
                            </button>
                        ))}
                        {stats.duplicates > 0 && (
                            <span className="text-xs text-slate-500">Duplicates are unticked so they aren't counted twice.</span>
                        )}
                    </div>

                    <div className="overflow-x-auto rounded-lg border border-slate-200">
                        <table className="min-w-full text-sm">
                            <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
                                <tr>
                                    <th className="px-3 py-2 w-8">
                                        <input type="checkbox" checked={allVisibleIncluded} onChange={toggleAllVisible} aria-label="Select all" />
                                    </th>
                                    <th className="px-3 py-2">Date</th>
                                    <th className="px-3 py-2">Paid to / from</th>
                                    <th className="px-3 py-2">Category</th>
                                    <th className="px-3 py-2 text-right">Amount</th>
                                </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100">
                                {visibleRows.map((row) => {
                                    const source = SOURCE_LABELS[row.category === 'Other' && row.source === 'none' ? 'none' : row.source] || SOURCE_LABELS.rule
                                    const changed = row.category !== row.suggested_category
                                    return (
                                        <tr key={row.id} className={row.include ? '' : 'opacity-50'}>
                                            <td className="px-3 py-2 align-top">
                                                <input type="checkbox" checked={row.include} onChange={() => toggleRow(row.id)} aria-label="Include transaction" />
                                            </td>
                                            <td className="px-3 py-2 align-top whitespace-nowrap text-slate-600">{formatDate(row.date)}</td>
                                            <td className="px-3 py-2 align-top max-w-xs">
                                                <p className="font-medium text-slate-900">
                                                    {row.merchant}
                                                    {row.duplicate && (
                                                        <span className="ml-2 rounded bg-slate-100 px-1.5 py-0.5 text-xs font-normal text-slate-500">
                                                            {row.duplicate_reason === 'other_file' ? `also in ${row.duplicate_of}` : 'already imported'}
                                                        </span>
                                                    )}
                                                </p>
                                                <p className="truncate text-xs text-slate-400" title={row.description}>
                                                    {files.length > 1 && <span className="mr-1 text-slate-500">{row.file} ·</span>}
                                                    {row.description}
                                                </p>
                                            </td>
                                            <td className="px-3 py-2 align-top">
                                                <div className="flex flex-col gap-1 sm:flex-row sm:items-center">
                                                    <div className="relative">
                                                        <span
                                                            className="pointer-events-none absolute left-2 top-1/2 h-2.5 w-2.5 -translate-y-1/2 rounded-full"
                                                            style={{ background: colors[row.category] || '#94a3b8' }}
                                                        />
                                                        <select
                                                            value={row.category}
                                                            onChange={(e) => changeCategory(row.id, e.target.value)}
                                                            className={`rounded-md border py-1 pl-6 pr-2 text-sm focus:outline-none ${changed ? 'border-indigo-400 ring-1 ring-indigo-200' : 'border-slate-300'}`}
                                                        >
                                                            {categories.map((c) => <option key={c} value={c}>{c}</option>)}
                                                        </select>
                                                    </div>
                                                    {changed ? (
                                                        <span className="w-fit rounded px-1.5 py-0.5 text-xs ring-1 bg-indigo-50 text-indigo-700 ring-indigo-200">{token ? 'Will remember' : 'Changed'}</span>
                                                    ) : (
                                                        <span className={`w-fit rounded px-1.5 py-0.5 text-xs ring-1 ${source.className}`}>{source.text}</span>
                                                    )}
                                                </div>
                                            </td>
                                            <td className={`px-3 py-2 align-top text-right font-medium whitespace-nowrap ${row.type === 'income' ? 'text-green-600' : 'text-slate-900'}`}>
                                                {row.type === 'income' ? '+' : '−'}₹{formatINR(row.amount)}
                                            </td>
                                        </tr>
                                    )
                                })}
                            </tbody>
                        </table>
                    </div>

                    <div className="mt-4 flex flex-col-reverse sm:flex-row sm:items-center sm:justify-between gap-3">
                        <p className="text-sm text-slate-500">
                            {!token
                                ? 'Change any category that looks wrong. Sign in to have your fixes remembered and your months saved.'
                                : stats.corrections > 0
                                    ? `${stats.corrections} correction${stats.corrections === 1 ? '' : 's'} will be saved as rules, so these merchants are categorized correctly next time.`
                                    : 'Change any category that looks wrong — your fixes are remembered for future uploads.'}
                        </p>
                        <div className="flex gap-2">
                            <button onClick={reset} disabled={saving} className="rounded-md border border-slate-300 px-4 py-2 text-sm text-slate-700 hover:border-slate-500">
                                Cancel
                            </button>
                            <button
                                onClick={handleSave}
                                disabled={saving || stats.included === 0}
                                className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:bg-slate-400"
                            >
                                {!token
                                    ? `See analysis (${stats.included})`
                                    : saving ? 'Saving…' : `Save ${stats.included} transaction${stats.included === 1 ? '' : 's'}`}
                            </button>
                        </div>
                    </div>
                </div>
            )}
        </div>
    )
}

export default StatementImport
