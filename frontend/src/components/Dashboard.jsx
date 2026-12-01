import { useEffect, useMemo, useState } from 'react'
import CategoryManager from './CategoryManager'
import AddExpense from './AddExpense'
import ExpenseList from './ExpenseList'
import StatementImport from './StatementImport'
import StatementHistory from './StatementHistory'
import StatementDetail from './StatementDetail'
import UnlockPdf from './UnlockPdf'
import { API_BASE_URL } from '../config'
import { buildLocalAnalysis, loadUnsaved, storeUnsaved } from '../utils/analysis'
import { readJson } from '../utils/http'

const TABS = [
    ['dashboard', 'Dashboard'],
    ['history', 'History'],
    ['unlock', 'Unlock PDF'],
]

// Reads "#dashboard/12" -> { tab: 'dashboard', importId: 12 }. Uploading and the
// analysis both live on the Dashboard; older links (#upload, #analysis,
// #history/12) are sent there too.
const readHash = () => {
    const [tab, id] = window.location.hash.replace(/^#/, '').split('/')
    const importId = Number(id) || null
    if (tab === 'analysis' || tab === 'upload') return { tab: 'dashboard', importId: null }
    if (tab === 'history' && importId) return { tab: 'dashboard', importId }
    return {
        tab: TABS.some(([key]) => key === tab) ? tab : 'dashboard',
        importId: tab === 'dashboard' ? importId : null,
    }
}

const UNSAVED = 'unsaved'

// Works with or without an account. Without one (token is null) you can upload
// and see the analysis; saving, history and your own categories need an account.
const Dashboard = ({ user, token, onLogout, onSignIn, onSignUp }) => {
    const [route, setRoute] = useState(readHash)
    const [refreshTrigger, setRefreshTrigger] = useState(0)
    const [notice, setNotice] = useState('')
    const [showImporter, setShowImporter] = useState(false)
    const [imports, setImports] = useState([])
    const [importsLoaded, setImportsLoaded] = useState(false)
    // Reviewed rows of an analysis that hasn't been saved: { rows, files, colors }.
    const [unsaved, setUnsaved] = useState(loadUnsaved)
    const unsavedAnalysis = useMemo(() => (unsaved ? buildLocalAnalysis(unsaved) : null), [unsaved])

    useEffect(() => {
        const onHashChange = () => setRoute(readHash())
        window.addEventListener('hashchange', onHashChange)
        return () => window.removeEventListener('hashchange', onHashChange)
    }, [])

    // Saved statements, newest period first (for the Dashboard's period picker).
    useEffect(() => {
        if (!token) return
        let cancelled = false
        const load = async () => {
            try {
                const response = await fetch(`${API_BASE_URL}/api/v1/imports`, {
                    headers: { Authorization: `Bearer ${token}` },
                })
                const data = await readJson(response)
                if (!cancelled && response.ok) setImports(data.imports || [])
            } catch (err) {
                console.error('Loading statements failed:', err)
            } finally {
                if (!cancelled) setImportsLoaded(true)
            }
        }
        load()
        return () => { cancelled = true }
    }, [token, refreshTrigger])

    // Adds a browser history entry, so the Back button returns to the previous view.
    const navigate = (tab, importId = null) => {
        window.history.pushState(null, '', `#${importId ? `${tab}/${importId}` : tab}`)
        setRoute(readHash())
        window.scrollTo(0, 0)
    }

    const refresh = () => setRefreshTrigger(prev => prev + 1)

    const keepUnsaved = (value) => {
        setUnsaved(value)
        storeUnsaved(value)
    }

    // Saves the unsaved analysis to the signed-in user's history. Returns an error message or ''.
    const saveUnsavedToHistory = async () => {
        try {
            const response = await fetch(`${API_BASE_URL}/api/v1/transactions/confirm`, {
                method: 'POST',
                headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
                body: JSON.stringify({ transactions: unsaved.rows }),
            })
            const data = await readJson(response)
            if (!response.ok) return data.message || 'Could not save this analysis'
            keepUnsaved(null)
            refresh()
            setNotice(`Saved ${data.imported} transactions to your history.`)
            navigate('dashboard', data.import_id)
            return ''
        } catch (err) {
            console.error('Saving analysis failed:', err)
            return 'Could not reach the server. Please try again.'
        }
    }

    const discardUnsaved = () => {
        keepUnsaved(null)
        navigate('dashboard')
    }

    // Which analysis the Dashboard shows: the one in the address, else an unsaved
    // one, else the latest saved statement.
    const requestedExists = route.importId && (!importsLoaded || imports.some((i) => i.id === route.importId))
    const selected = requestedExists
        ? route.importId
        : (unsavedAnalysis ? UNSAVED : imports[0]?.id ?? null)

    const analysisFor = (selection) => {
        if (selection === UNSAVED && unsavedAnalysis) {
            return (
                <StatementDetail
                    key={`${UNSAVED}-${unsavedAnalysis.start_date}-${unsavedAnalysis.count}-${unsavedAnalysis.spent}`}
                    token={token}
                    localData={unsavedAnalysis}
                    rows={unsaved.rows}
                    onDiscard={discardUnsaved}
                    onSaveToHistory={saveUnsavedToHistory}
                    onSignIn={onSignIn}
                    onSignUp={onSignUp}
                />
            )
        }
        if (selection && selection !== UNSAVED) {
            return (
                <StatementDetail
                    key={selection}
                    token={token}
                    importId={selection}
                    refreshTrigger={refreshTrigger}
                    onDeleted={(msg) => {
                        setNotice(msg)
                        refresh()
                        navigate('dashboard')
                    }}
                />
            )
        }
        return null
    }

    const uploadButton = (label = 'Upload statement') => (
        <button
            onClick={() => { setNotice(''); setShowImporter(true); window.scrollTo(0, 0) }}
            className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700"
        >
            {label}
        </button>
    )

    // The upload box. `closable` adds a way back to the analysis it was opened over.
    const importer = (closable) => (
        <div className="mb-6">
            {closable && (
                <div className="mb-2 flex justify-end">
                    <button onClick={() => setShowImporter(false)} className="text-sm text-slate-500 hover:text-slate-800">
                        Close ×
                    </button>
                </div>
            )}
            <StatementImport
                token={token}
                refreshTrigger={refreshTrigger}
                onSignIn={onSignIn}
                onSignUp={onSignUp}
                onImported={(importId) => {
                    setShowImporter(false)
                    refresh()
                    navigate('dashboard', importId)
                }}
                onAnalyze={(result) => {
                    setShowImporter(false)
                    keepUnsaved(result)
                    navigate('dashboard')
                }}
            />
        </div>
    )

    return (
        <div className="min-h-screen bg-slate-50 text-slate-900">
            <header className="bg-white border-b border-slate-200 shadow-sm">
                <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
                    <div className="flex justify-between items-center py-4">
                        <h1 className="text-2xl font-bold text-slate-900">
                            Personal Finance Tracker
                        </h1>
                        {token ? (
                            <div className="flex items-center gap-4">
                                <span className="hidden text-slate-600 sm:inline">
                                    Welcome, {user?.email}
                                </span>
                                <button
                                    onClick={onLogout}
                                    className="px-4 py-2 border border-slate-300 rounded-md text-slate-700 hover:text-slate-900 hover:border-slate-500 transition-colors"
                                >
                                    Logout
                                </button>
                            </div>
                        ) : (
                            <div className="flex items-center gap-2">
                                <button
                                    onClick={onSignIn}
                                    className="px-3 py-2 rounded-md text-sm font-medium text-slate-700 hover:text-slate-900"
                                >
                                    Sign in
                                </button>
                                <button
                                    onClick={onSignUp}
                                    className="px-3 py-2 rounded-md bg-slate-900 text-sm font-medium text-white hover:bg-slate-700"
                                >
                                    Create account
                                </button>
                            </div>
                        )}
                    </div>
                    <nav className="-mb-px flex gap-6" aria-label="Sections">
                        {TABS.map(([key, label]) => (
                            <button
                                key={key}
                                onClick={() => { setNotice(''); navigate(key) }}
                                aria-current={route.tab === key ? 'page' : undefined}
                                className={`border-b-2 px-1 pb-3 text-sm font-medium ${route.tab === key
                                    ? 'border-slate-900 text-slate-900'
                                    : 'border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-700'}`}
                            >
                                {label}
                            </button>
                        ))}
                    </nav>
                </div>
            </header>

            <main className="max-w-7xl mx-auto py-6 sm:px-6 lg:px-8">
                <div className="px-4 py-6 sm:px-0">
                    {notice && (
                        <div className="mb-4 flex items-start justify-between gap-3 rounded-lg bg-green-50 px-4 py-3 text-sm text-green-800 ring-1 ring-green-200">
                            <span>{notice}</span>
                            <button onClick={() => setNotice('')} className="text-green-700 hover:text-green-900" aria-label="Dismiss">×</button>
                        </div>
                    )}

                    {/* ---------------- Unlock PDF: remove a statement's password ---------------- */}
                    {route.tab === 'unlock' && (
                        <UnlockPdf onGoToDashboard={() => { setShowImporter(true); navigate('dashboard') }} />
                    )}

                    {/* ---------------- History: manage saved statements ---------------- */}
                    {route.tab === 'history' && !token && (
                        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-8 text-center">
                            <h2 className="text-lg font-semibold text-slate-900">Keep a history of every month</h2>
                            <p className="mx-auto mt-2 max-w-xl text-sm text-slate-600">
                                With a free account, each statement you upload is saved here with its date range and analysis,
                                you can download reports any time, and the app remembers how you categorize each shop or person.
                            </p>
                            <div className="mt-5 flex justify-center gap-2">
                                <button onClick={onSignUp} className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700">
                                    Create account
                                </button>
                                <button onClick={onSignIn} className="rounded-md border border-slate-300 px-4 py-2 text-sm text-slate-700 hover:border-slate-500">
                                    Sign in
                                </button>
                            </div>
                        </div>
                    )}

                    {route.tab === 'history' && token && (
                        <StatementHistory
                            token={token}
                            refreshTrigger={refreshTrigger}
                            onOpen={(importId) => { setNotice(''); navigate('dashboard', importId) }}
                            onChanged={refresh}
                        />
                    )}

                    {/* ---------------- Dashboard (guest) ---------------- */}
                    {route.tab === 'dashboard' && !token && (unsavedAnalysis ? (
                        <>
                            {showImporter
                                ? importer(true)
                                : <div className="mb-4 flex justify-end">{uploadButton('Upload another statement')}</div>}
                            {analysisFor(UNSAVED)}
                        </>
                    ) : (
                        <>
                        <div className="mb-6 bg-white rounded-xl shadow-sm border border-slate-200 p-8">
                            <h2 className="text-2xl font-semibold text-slate-900">See where your money went</h2>
                            <p className="mt-2 max-w-2xl text-slate-600">
                                Upload your bank or UPI statement (PDF, Excel or CSV) and every transaction is sorted into
                                categories like food, groceries, bills and travel. No account needed to try it.
                            </p>
                            <ol className="mt-5 grid gap-3 text-sm text-slate-700 sm:grid-cols-3">
                                <li className="rounded-lg bg-slate-50 p-4"><span className="font-semibold">1. Upload</span> one or more statements below, even password-protected PDFs.</li>
                                <li className="rounded-lg bg-slate-50 p-4"><span className="font-semibold">2. Review</span> the suggested categories and fix anything.</li>
                                <li className="rounded-lg bg-slate-50 p-4"><span className="font-semibold">3. See</span> your spending by category and top payees here, and download an Excel report.</li>
                            </ol>
                        </div>
                        {importer(false)}
                        </>
                    ))}

                    {/* ---------------- Dashboard (signed in) ---------------- */}
                    {route.tab === 'dashboard' && token && (
                        <>
                            {showImporter && (imports.length > 0 || unsavedAnalysis) && importer(true)}

                            {(imports.length > 0 || unsavedAnalysis) && !showImporter && (
                                <div className="mb-6 flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:flex-row sm:items-end sm:justify-between">
                                    <label className="flex flex-col gap-1 text-sm text-slate-600 sm:min-w-[22rem]">
                                        Showing the analysis for
                                        <select
                                            value={selected ?? ''}
                                            onChange={(e) => {
                                                setNotice('')
                                                const value = e.target.value
                                                navigate('dashboard', value === UNSAVED ? null : Number(value))
                                            }}
                                            className="rounded-md border border-slate-300 bg-white px-3 py-2 text-base font-medium text-slate-900 focus:border-slate-500 focus:outline-none"
                                        >
                                            {unsavedAnalysis && (
                                                <option value={UNSAVED}>{unsavedAnalysis.period} (not saved yet)</option>
                                            )}
                                            {imports.map((item) => (
                                                <option key={item.id} value={item.id}>
                                                    {item.period} · {item.files.join(', ')}
                                                </option>
                                            ))}
                                        </select>
                                    </label>
                                    <div className="flex gap-2">
                                        <button
                                            onClick={() => navigate('history')}
                                            className="rounded-md border border-slate-300 px-4 py-2 text-sm text-slate-700 hover:border-slate-500"
                                        >
                                            All statements
                                        </button>
                                        {uploadButton()}
                                    </div>
                                </div>
                            )}

                            {analysisFor(selected) ?? (importsLoaded ? (
                                <>
                                    <div className="mb-6 bg-white rounded-xl shadow-sm border border-slate-200 p-8">
                                        <h2 className="text-xl font-semibold text-slate-900">Your analysis will appear here</h2>
                                        <p className="mt-2 max-w-2xl text-slate-600">
                                            Upload your first bank or UPI statement below to see your spending by category, your top
                                            payees and every transaction. Each month you save is kept in History.
                                        </p>
                                    </div>
                                    {importer(false)}
                                </>
                            ) : (
                                <p className="mb-6 text-sm text-slate-500">Loading…</p>
                            ))}

                            <h2 className="mt-10 mb-4 text-lg font-semibold text-slate-900">Categories & manual expenses</h2>
                            <CategoryManager token={token} onCategoryAdded={refresh} refreshTrigger={refreshTrigger} />
                            <AddExpense token={token} onExpenseAdded={refresh} onCategoryAdded={refresh} refreshTrigger={refreshTrigger} />
                            <ExpenseList token={token} refreshTrigger={refreshTrigger} onExpenseDeleted={refresh} onExpenseUpdated={refresh} />
                        </>
                    )}
                </div>
            </main>
        </div>
    )
}

export default Dashboard
