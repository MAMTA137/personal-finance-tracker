import { useEffect, useMemo, useState } from 'react'
import CategoryManager from './CategoryManager'
import AddExpense from './AddExpense'
import ExpenseList from './ExpenseList'
import StatementImport from './StatementImport'
import StatementHistory from './StatementHistory'
import StatementDetail from './StatementDetail'
import { API_BASE_URL } from '../config'
import { buildLocalAnalysis, loadUnsaved, storeUnsaved } from '../utils/analysis'
import { readJson } from '../utils/http'

const TABS = [
    ['dashboard', 'Dashboard'],
    ['upload', 'Upload'],
    ['history', 'History'],
]

// Reads "#history/12" -> { tab: 'history', importId: 12 }. "#analysis" is the
// page for an analysis that isn't saved (guests, or before saving).
const readHash = () => {
    const [tab, id] = window.location.hash.replace(/^#/, '').split('/')
    return {
        tab: TABS.some(([key]) => key === tab) || tab === 'analysis' ? tab : 'dashboard',
        importId: tab === 'history' && Number(id) ? Number(id) : null,
    }
}

// Works with or without an account. Without one (token is null) you can upload
// and see the analysis; saving, history and your own categories need an account.
const Dashboard = ({ user, token, onLogout, onSignIn, onSignUp }) => {
    const [route, setRoute] = useState(readHash)
    const [historyNotice, setHistoryNotice] = useState('')
    // Reviewed rows of an analysis that hasn't been saved: { rows, files, colors }.
    const [unsaved, setUnsaved] = useState(loadUnsaved)
    const unsavedAnalysis = useMemo(() => (unsaved ? buildLocalAnalysis(unsaved) : null), [unsaved])

    const keepUnsaved = (value) => {
        setUnsaved(value)
        storeUnsaved(value)
    }

    useEffect(() => {
        const onHashChange = () => setRoute(readHash())
        window.addEventListener('hashchange', onHashChange)
        return () => window.removeEventListener('hashchange', onHashChange)
    }, [])

    // Adds a browser history entry, so the Back button returns to the previous tab.
    const navigate = (tab, importId = null) => {
        window.history.pushState(null, '', `#${importId ? `${tab}/${importId}` : tab}`)
        setRoute(readHash())
        window.scrollTo(0, 0)
    }
    const [refreshTrigger, setRefreshTrigger] = useState(0)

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
            setRefreshTrigger(prev => prev + 1)
            if (data.import_id) navigate('history', data.import_id)
            return ''
        } catch (err) {
            console.error('Saving analysis failed:', err)
            return 'Could not reach the server. Please try again.'
        }
    }

    const discardUnsaved = () => {
        keepUnsaved(null)
        navigate(token ? 'dashboard' : 'upload')
    }

    const activeTab = route.tab === 'analysis' ? 'upload' : route.tab
    const [summary, setSummary] = useState({
        totalSpent: 0,
        monthlySpent: 0,
        highestCategory: 'N/A',
        transactions: 0
    })
    const [summaryError, setSummaryError] = useState('')
    const [categoryData, setCategoryData] = useState([])
    const [dailyData, setDailyData] = useState({ labels: [], values: [] })
    const [recentTransactions, setRecentTransactions] = useState([])

    const handleExpenseAdded = () => {
        setRefreshTrigger(prev => prev + 1)
    }

    const handleExpenseDeleted = () => {
        setRefreshTrigger(prev => prev + 1)
    }

    const handleCategoryAdded = () => {
        setRefreshTrigger(prev => prev + 1)
    }

    useEffect(() => {
        if (!token) return

        const fetchSummary = async () => {
            try {
                const response = await fetch(`${API_BASE_URL}/api/v1/dashboard`, {
                    method: 'GET',
                    headers: {
                        'Authorization': `Bearer ${token}`,
                        'Content-Type': 'application/json'
                    }
                })

                if (response.ok) {
                    const data = await response.json()
                    setSummary(data)
                    setSummaryError('')
                } else {
                    setSummaryError('Unable to load dashboard summary')
                }
            } catch (error) {
                setSummaryError('Network error while loading summary')
                console.error('Error fetching dashboard summary:', error)
            }
        }

        const fetchAnalytics = async () => {
            try {
                const [categoryResponse, dailyResponse, recentResponse] = await Promise.all([
                    fetch(`${API_BASE_URL}/api/v1/analytics/category`, {
                        headers: { 'Authorization': `Bearer ${token}`, 'Content-Type': 'application/json' }
                    }),
                    fetch(`${API_BASE_URL}/api/v1/analytics/daily`, {
                        headers: { 'Authorization': `Bearer ${token}`, 'Content-Type': 'application/json' }
                    }),
                    fetch(`${API_BASE_URL}/api/v1/analytics/recent`, {
                        headers: { 'Authorization': `Bearer ${token}`, 'Content-Type': 'application/json' }
                    })
                ])

                if (categoryResponse.ok) {
                    const categoryJson = await categoryResponse.json()
                    setCategoryData(categoryJson.categories || [])
                }

                if (dailyResponse.ok) {
                    const dailyJson = await dailyResponse.json()
                    setDailyData(dailyJson)
                }

                if (recentResponse.ok) {
                    const recentJson = await recentResponse.json()
                    setRecentTransactions(recentJson.transactions || [])
                }
            } catch (error) {
                console.error('Error fetching analytics:', error)
            }
        }

        fetchSummary()
        fetchAnalytics()
    }, [token, refreshTrigger])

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
                                onClick={() => { setHistoryNotice(''); navigate(key) }}
                                aria-current={activeTab === key ? 'page' : undefined}
                                className={`border-b-2 px-1 pb-3 text-sm font-medium ${activeTab === key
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
                    {route.tab === 'upload' && (
                        <StatementImport
                            token={token}
                            onImported={(importId) => {
                                setRefreshTrigger(prev => prev + 1)
                                if (importId) navigate('history', importId)
                            }}
                            onAnalyze={(result) => {
                                keepUnsaved(result)
                                navigate('analysis')
                            }}
                        />
                    )}

                    {route.tab === 'analysis' && (unsavedAnalysis ? (
                        <StatementDetail
                            key={`${unsavedAnalysis.start_date}-${unsavedAnalysis.count}-${unsavedAnalysis.spent}`}
                            token={token}
                            localData={unsavedAnalysis}
                            rows={unsaved.rows}
                            backLabel="← Upload another statement"
                            onBack={() => navigate('upload')}
                            onDiscard={discardUnsaved}
                            onSaveToHistory={saveUnsavedToHistory}
                            onSignIn={onSignIn}
                            onSignUp={onSignUp}
                        />
                    ) : (
                        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
                            <p className="text-slate-700">There's no analysis to show yet.</p>
                            <button onClick={() => navigate('upload')} className="mt-3 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700">
                                Upload a statement
                            </button>
                        </div>
                    ))}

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

                    {route.tab === 'history' && token && (route.importId ? (
                        <StatementDetail
                            key={route.importId}
                            token={token}
                            importId={route.importId}
                            onBack={() => navigate('history')}
                            onDeleted={(msg) => {
                                setHistoryNotice(msg)
                                setRefreshTrigger(prev => prev + 1)
                                navigate('history')
                            }}
                        />
                    ) : (
                        <StatementHistory
                            key={historyNotice}
                            token={token}
                            refreshTrigger={refreshTrigger}
                            notice={historyNotice}
                            onOpen={(importId) => { setHistoryNotice(''); navigate('history', importId) }}
                            onChanged={() => setRefreshTrigger(prev => prev + 1)}
                        />
                    ))}

                    {route.tab === 'dashboard' && !token && (
                        <div className="space-y-6">
                            <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-8">
                                <h2 className="text-2xl font-semibold text-slate-900">See where your money went</h2>
                                <p className="mt-2 max-w-2xl text-slate-600">
                                    Upload your bank or UPI statement (PDF, Excel or CSV) and every transaction is sorted into
                                    categories like food, groceries, bills and travel. No account needed to try it.
                                </p>
                                <ol className="mt-5 grid gap-3 text-sm text-slate-700 sm:grid-cols-3">
                                    <li className="rounded-lg bg-slate-50 p-4"><span className="font-semibold">1. Upload</span> one or more statements, even password-protected PDFs.</li>
                                    <li className="rounded-lg bg-slate-50 p-4"><span className="font-semibold">2. Review</span> the suggested categories and fix anything.</li>
                                    <li className="rounded-lg bg-slate-50 p-4"><span className="font-semibold">3. See</span> your spending by category and top payees, and download an Excel report.</li>
                                </ol>
                                <div className="mt-6 flex flex-wrap gap-2">
                                    <button onClick={() => navigate('upload')} className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700">
                                        Upload a statement
                                    </button>
                                    {unsavedAnalysis && (
                                        <button onClick={() => navigate('analysis')} className="rounded-md border border-slate-300 px-4 py-2 text-sm text-slate-700 hover:border-slate-500">
                                            View your analysis ({unsavedAnalysis.period})
                                        </button>
                                    )}
                                </div>
                                <p className="mt-4 text-xs text-slate-500">
                                    Without an account, your analysis isn't saved: it stays in this browser tab only.{' '}
                                    <button onClick={onSignUp} className="underline hover:text-slate-800">Create a free account</button> to keep a monthly history.
                                </p>
                            </div>
                        </div>
                    )}

                    {route.tab === 'dashboard' && token && (<>
                    {unsavedAnalysis && (
                        <div className="mb-6 flex flex-col gap-3 rounded-xl bg-indigo-50 p-4 text-sm text-indigo-900 ring-1 ring-indigo-200 sm:flex-row sm:items-center sm:justify-between">
                            <p>You have an analysis of <span className="font-semibold">{unsavedAnalysis.period}</span> that isn't saved yet.</p>
                            <div className="flex shrink-0 gap-2">
                                <button onClick={() => navigate('analysis')} className="rounded-md bg-slate-900 px-3 py-1.5 font-medium text-white hover:bg-slate-700">
                                    View and save
                                </button>
                                <button onClick={discardUnsaved} className="rounded-md border border-indigo-300 bg-white px-3 py-1.5 hover:border-indigo-500">
                                    Discard
                                </button>
                            </div>
                        </div>
                    )}
                    <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-6">
                        <div className="bg-white rounded-lg shadow-sm border border-slate-200 p-4">
                            <p className="text-sm font-medium text-slate-500">Total Expenses</p>
                            <p className="text-2xl font-semibold text-slate-900">₹{summary.totalSpent.toFixed(2)}</p>
                        </div>
                        <div className="bg-white rounded-lg shadow-sm border border-slate-200 p-4">
                            <p className="text-sm font-medium text-slate-500">Current Month Expenses</p>
                            <p className="text-2xl font-semibold text-slate-900">₹{summary.monthlySpent.toFixed(2)}</p>
                        </div>
                        <div className="bg-white rounded-lg shadow-sm border border-slate-200 p-4">
                            <p className="text-sm font-medium text-slate-500">Highest Category</p>
                            <p className="text-2xl font-semibold text-slate-900">{summary.highestCategory}</p>
                        </div>
                        <div className="bg-white rounded-lg shadow-sm border border-slate-200 p-4">
                            <p className="text-sm font-medium text-slate-500">Number of Transactions</p>
                            <p className="text-2xl font-semibold text-slate-900">{summary.transactions}</p>
                        </div>
                    </div>
                    {summaryError && (
                        <div className="mb-4 text-sm text-red-600">{summaryError}</div>
                    )}

                    <div className="grid grid-cols-1 xl:grid-cols-3 gap-6 mb-6">
                        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6 xl:col-span-2">
                            <div className="flex items-center justify-between mb-4">
                                <h2 className="text-lg font-semibold text-slate-900">Spending by Category</h2>
                                <span className="text-sm text-slate-500">This month</span>
                            </div>
                            <div className="space-y-3">
                                {categoryData.length === 0 ? (
                                    <p className="text-sm text-slate-500">No expense data yet.</p>
                                ) : categoryData.map((item, index) => (
                                    <div key={item.name}>
                                        <div className="flex justify-between text-sm text-slate-700 mb-1">
                                            <span>{item.name}</span>
                                            <span>₹{item.amount.toFixed(2)} • {item.percentage}%</span>
                                        </div>
                                        <div className="h-2 rounded-full bg-slate-100">
                                            <div
                                                className="h-2 rounded-full"
                                                style={{
                                                    width: `${Math.max(item.percentage, 8)}%`,
                                                    background: ['#2563eb', '#10b981', '#8b5cf6', '#f59e0b', '#ef4444'][index % 5]
                                                }}
                                            />
                                        </div>
                                    </div>
                                ))}
                            </div>
                        </div>

                        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
                            <div className="flex items-center justify-between mb-4">
                                <h2 className="text-lg font-semibold text-slate-900">Daily Spending</h2>
                                <span className="text-sm text-slate-500">Last 7 days</span>
                            </div>
                            <div className="flex items-end gap-2 h-40 mt-4">
                                {dailyData.values.length === 0 ? (
                                    <p className="text-sm text-slate-500">No daily data yet.</p>
                                ) : dailyData.values.map((value, index) => (
                                    <div key={dailyData.labels[index]} className="flex-1 flex flex-col items-center gap-2">
                                        <div className="w-full rounded-t-md bg-slate-900" style={{ height: `${Math.max((value / Math.max(...dailyData.values, 1)) * 100, 8)}%` }} />
                                        <span className="text-xs text-slate-500">{dailyData.labels[index]}</span>
                                    </div>
                                ))}
                            </div>
                        </div>
                    </div>

                    <div className="grid grid-cols-1 xl:grid-cols-3 gap-6 mb-6">
                        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6 xl:col-span-2">
                            <div className="flex items-center justify-between mb-4">
                                <h2 className="text-lg font-semibold text-slate-900">Recent Transactions</h2>
                                <span className="text-sm text-slate-500">Latest 5</span>
                            </div>
                            <div className="space-y-3">
                                {recentTransactions.length === 0 ? (
                                    <p className="text-sm text-slate-500">No recent expenses yet.</p>
                                ) : recentTransactions.map((transaction) => (
                                    <div key={transaction.id} className="flex items-center justify-between border-b border-slate-100 pb-3 last:border-b-0 last:pb-0">
                                        <div>
                                            <p className="font-medium text-slate-900">{transaction.description}</p>
                                            <p className="text-sm text-slate-500">{transaction.category?.name || 'Uncategorized'} • {new Date(transaction.date).toLocaleDateString()}</p>
                                        </div>
                                        <span className="font-semibold text-slate-900">₹{transaction.amount.toFixed(2)}</span>
                                    </div>
                                ))}
                            </div>
                        </div>

                        <div className="bg-gradient-to-br from-slate-900 to-slate-700 rounded-xl shadow-sm p-6 text-white">
                            <h2 className="text-lg font-semibold mb-3">Dashboard Overview</h2>
                            <p className="text-sm text-slate-300">Track your spending patterns, review recent activity, and keep your categories organized from one place.</p>
                        </div>
                    </div>

                    {/* Category Manager */}
                    <CategoryManager token={token} onCategoryAdded={handleCategoryAdded} />

                    {/* Add Expense Form */}
                    <AddExpense token={token} onExpenseAdded={handleExpenseAdded} />

                    {/* Expense List */}
                    <ExpenseList token={token} refreshTrigger={refreshTrigger} onExpenseDeleted={handleExpenseDeleted} />
                    </>)}
                </div>
            </main>
        </div>
    )
}

export default Dashboard