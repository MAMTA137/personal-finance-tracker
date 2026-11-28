import { useEffect, useMemo, useState } from 'react'
import ConfirmModal from './ConfirmModal'
import RankedBars from './RankedBars'
import { API_BASE_URL } from '../config'
import { downloadReport } from '../utils/reports'
import { formatDay, formatINR } from '../utils/format'

// The full analysis of one statement upload: a saved one (importId, loaded from
// the backend) or an unsaved one built in the browser (localData + its rows).
const StatementDetail = ({
    token, importId, localData, rows, onBack, backLabel = '← All statements', refreshTrigger = 0,
    onDeleted, onDiscard, onSaveToHistory, onSignIn, onSignUp,
}) => {
    const [data, setData] = useState(localData ?? null)
    const [saving, setSaving] = useState(false)
    const [error, setError] = useState('')
    const [categoryFilter, setCategoryFilter] = useState(null)
    const [typeFilter, setTypeFilter] = useState('all')
    const [downloading, setDownloading] = useState(false)
    const [confirmDelete, setConfirmDelete] = useState(false)
    const [deleting, setDeleting] = useState(false)

    useEffect(() => {
        if (localData) return undefined
        let cancelled = false
        const load = async () => {
            try {
                const response = await fetch(`${API_BASE_URL}/api/v1/imports/${importId}`, {
                    headers: { Authorization: `Bearer ${token}` },
                })
                const json = await response.json()
                if (cancelled) return
                if (response.ok) setData(json)
                else setError(json.message || 'Could not load this statement')
            } catch (err) {
                console.error('Loading statement failed:', err)
                if (!cancelled) setError('Network error while loading this statement')
            }
        }
        load()
        return () => { cancelled = true }
    }, [token, importId, localData, refreshTrigger])

    const visibleTransactions = useMemo(() => {
        if (!data) return []
        return data.transactions.filter((t) =>
            (!categoryFilter || (t.type === 'expense' && t.category === categoryFilter)) &&
            (typeFilter === 'all' || t.type === typeFilter))
    }, [data, categoryFilter, typeFilter])

    const handleDownload = async () => {
        setDownloading(true)
        setError(await downloadReport(token, data, rows))
        setDownloading(false)
    }

    const handleSave = async () => {
        setSaving(true)
        setError(await onSaveToHistory())
        setSaving(false)
    }

    const handleDelete = async () => {
        if (data.local) {
            onDiscard?.()
            return
        }
        setDeleting(true)
        try {
            const response = await fetch(`${API_BASE_URL}/api/v1/imports/${importId}`, {
                method: 'DELETE',
                headers: { Authorization: `Bearer ${token}` },
            })
            const json = await response.json()
            if (!response.ok) {
                setError(json.message || 'Could not delete this statement')
                setConfirmDelete(false)
                return
            }
            onDeleted?.(`Deleted ${data.period} (${json.deleted_transactions} transactions).`)
        } catch (err) {
            console.error('Delete failed:', err)
            setError('Network error while deleting')
        } finally {
            setDeleting(false)
        }
    }

    // Shown only when the page has somewhere to go back to (not when embedded in the Dashboard).
    const backLink = onBack ? (
        <button onClick={onBack} className="mb-4 text-sm font-medium text-slate-600 hover:text-slate-900">
            {backLabel}
        </button>
    ) : null

    if (!data) {
        return (
            <div>
                {backLink}
                <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
                    {error ? <p className="text-sm text-red-600">{error}</p> : <p className="text-sm text-slate-500">Loading…</p>}
                </div>
            </div>
        )
    }

    const net = data.received - data.spent

    return (
        <div>
            {backLink}

            <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6 mb-6">
                <div className="flex flex-col gap-4 md:flex-row md:items-start md:justify-between">
                    <div className="min-w-0">
                        <p className="text-sm text-slate-500">Statement period</p>
                        <h2 className="text-2xl font-semibold text-slate-900">{data.period}</h2>
                        <p className="mt-1 truncate text-sm text-slate-500" title={data.files.join(', ')}>
                            {data.files.join(', ')}
                            {data.imported_at && <> · saved {formatDay(data.imported_at)}</>}
                        </p>
                        {data.manual_count > 0 && (
                            <p className="mt-1 text-sm text-slate-500">
                                Includes {data.manual_count} expense{data.manual_count === 1 ? '' : 's'} you added manually in this period.
                            </p>
                        )}
                    </div>
                    <div className="flex gap-2">
                        <button
                            onClick={handleDownload}
                            disabled={downloading}
                            className="rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:border-slate-500 disabled:text-slate-400"
                        >
                            {downloading ? 'Preparing…' : 'Download report'}
                        </button>
                        <button
                            onClick={() => setConfirmDelete(true)}
                            className="rounded-md border border-red-200 px-3 py-1.5 text-sm text-red-600 hover:border-red-400 hover:bg-red-50"
                        >
                            {data.local ? 'Discard' : 'Delete'}
                        </button>
                    </div>
                </div>
                {data.local && (
                    <div className="mt-4 flex flex-col gap-3 rounded-lg bg-indigo-50 p-4 text-sm text-indigo-900 ring-1 ring-indigo-200 sm:flex-row sm:items-center sm:justify-between">
                        {token ? (
                            <>
                                <p>This analysis isn't saved yet. Save it to keep it in your History.</p>
                                <button
                                    onClick={handleSave}
                                    disabled={saving}
                                    className="shrink-0 rounded-md bg-slate-900 px-3 py-1.5 font-medium text-white hover:bg-slate-700 disabled:bg-slate-400"
                                >
                                    {saving ? 'Saving…' : 'Save to my history'}
                                </button>
                            </>
                        ) : (
                            <>
                                <p>
                                    You're using the app without an account, so this analysis is kept only in this browser tab.
                                    Create a free account to save it, keep a monthly history and have your category fixes remembered.
                                </p>
                                <div className="flex shrink-0 gap-2">
                                    <button onClick={onSignUp} className="rounded-md bg-slate-900 px-3 py-1.5 font-medium text-white hover:bg-slate-700">
                                        Create account
                                    </button>
                                    <button onClick={onSignIn} className="rounded-md border border-indigo-300 bg-white px-3 py-1.5 text-indigo-900 hover:border-indigo-500">
                                        Sign in
                                    </button>
                                </div>
                            </>
                        )}
                    </div>
                )}
                {error && <p className="mt-3 text-sm text-red-600">{error}</p>}

                <dl className="mt-6 grid grid-cols-2 gap-4 md:grid-cols-4">
                    <div className="rounded-lg bg-slate-50 p-4">
                        <dt className="text-sm text-slate-500">Money out</dt>
                        <dd className="text-2xl font-semibold text-slate-900">₹{formatINR(data.spent)}</dd>
                    </div>
                    <div className="rounded-lg bg-slate-50 p-4">
                        <dt className="text-sm text-slate-500">Money in</dt>
                        <dd className="text-2xl font-semibold text-green-700">₹{formatINR(data.received)}</dd>
                    </div>
                    <div className="rounded-lg bg-slate-50 p-4">
                        <dt className="text-sm text-slate-500">Net</dt>
                        <dd className={`text-2xl font-semibold ${net < 0 ? 'text-red-600' : 'text-green-700'}`}>
                            {net < 0 ? '−' : '+'}₹{formatINR(Math.abs(net))}
                        </dd>
                    </div>
                    <div className="rounded-lg bg-slate-50 p-4">
                        <dt className="text-sm text-slate-500">Transactions</dt>
                        <dd className="text-2xl font-semibold text-slate-900">{data.count}</dd>
                    </div>
                </dl>
            </div>

            <div className="grid grid-cols-1 gap-6 mb-6 lg:grid-cols-2">
                <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
                    <h3 className="text-lg font-semibold text-slate-900">Where your money went</h3>
                    <p className="mb-3 text-sm text-slate-500">Spending by category. Click one to see its transactions.</p>
                    <RankedBars items={data.by_category} selected={categoryFilter} onSelect={setCategoryFilter} />
                </div>
                <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
                    <h3 className="text-lg font-semibold text-slate-900">Top people & places</h3>
                    <p className="mb-3 text-sm text-slate-500">The 10 payees you spent the most with.</p>
                    <RankedBars items={data.top_payees} unitLabel="payment" />
                </div>
            </div>

            <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
                <div className="mb-3 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                    <h3 className="text-lg font-semibold text-slate-900">
                        Transactions <span className="text-sm font-normal text-slate-500">({visibleTransactions.length})</span>
                    </h3>
                    <div className="flex flex-wrap items-center gap-2">
                        {categoryFilter && (
                            <button
                                onClick={() => setCategoryFilter(null)}
                                className="rounded-full bg-slate-900 px-3 py-1 text-sm text-white"
                                aria-label={`Clear filter ${categoryFilter}`}
                            >
                                {categoryFilter} ×
                            </button>
                        )}
                        {[['all', 'All'], ['expense', 'Money out'], ['income', 'Money in']].map(([key, label]) => (
                            <button
                                key={key}
                                onClick={() => setTypeFilter(key)}
                                className={`rounded-full px-3 py-1 text-sm ${typeFilter === key ? 'bg-slate-200 text-slate-900' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'}`}
                            >
                                {label}
                            </button>
                        ))}
                    </div>
                </div>

                <div className="overflow-x-auto rounded-lg border border-slate-200">
                    <table className="min-w-full text-sm">
                        <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
                            <tr>
                                <th className="px-3 py-2">Date</th>
                                <th className="px-3 py-2">Paid to / from</th>
                                <th className="px-3 py-2">Category</th>
                                <th className="px-3 py-2 text-right">Amount</th>
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                            {visibleTransactions.length === 0 ? (
                                <tr><td colSpan={4} className="px-3 py-6 text-center text-slate-500">No transactions match this filter.</td></tr>
                            ) : visibleTransactions.map((t) => (
                                <tr key={t.id}>
                                    <td className="px-3 py-2 whitespace-nowrap text-slate-600">{formatDay(t.date)}</td>
                                    <td className="px-3 py-2 max-w-xs">
                                        <p className="font-medium text-slate-900">
                                            {t.merchant}
                                            {t.manual && (
                                                <span className="ml-2 rounded bg-slate-100 px-1.5 py-0.5 text-xs font-normal text-slate-600">Added manually</span>
                                            )}
                                        </p>
                                        <p className="truncate text-xs text-slate-400" title={t.description}>{t.description}</p>
                                    </td>
                                    <td className="px-3 py-2 whitespace-nowrap">
                                        <span className="inline-flex items-center gap-1.5 text-slate-700">
                                            <span className="h-2.5 w-2.5 rounded-full" style={{ background: data.colors[t.category] || '#94a3b8' }} />
                                            {t.category}
                                        </span>
                                    </td>
                                    <td className={`px-3 py-2 text-right font-medium whitespace-nowrap tabular-nums ${t.type === 'income' ? 'text-green-700' : 'text-slate-900'}`}>
                                        {t.type === 'income' ? '+' : '−'}₹{formatINR(t.amount)}
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            </div>

            <ConfirmModal
                isOpen={confirmDelete}
                title={data.local ? 'Discard this analysis?' : 'Delete this statement?'}
                message={data.local
                    ? `This analysis of ${data.period} hasn't been saved, so it will be gone. You can upload the statement again any time.`
                    : `This removes the ${data.statement_count ?? data.count} transactions from ${data.period} that this upload added. Your saved category rules${data.manual_count ? ' and the expenses you added manually' : ''} are kept. This can't be undone.`}
                confirmText={data.local ? 'Discard' : deleting ? 'Deleting…' : 'Delete'}
                isDangerous
                onConfirm={handleDelete}
                onCancel={() => setConfirmDelete(false)}
            />
        </div>
    )
}

export default StatementDetail
