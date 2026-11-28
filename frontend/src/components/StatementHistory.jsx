import { useEffect, useState } from 'react'
import ConfirmModal from './ConfirmModal'
import { API_BASE_URL } from '../config'
import { downloadReport } from '../utils/reports'
import { formatDay, formatINR } from '../utils/format'

const API = `${API_BASE_URL}/api/v1`

// Saved statement uploads: the period each covers, its totals, and actions to
// download an Excel report or delete the upload with all its transactions.
const StatementHistory = ({ token, refreshTrigger, onChanged, onOpen, notice = '' }) => {
    const [imports, setImports] = useState([])
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState('')
    const [message, setMessage] = useState(notice)
    const [downloadingId, setDownloadingId] = useState(null)
    const [toDelete, setToDelete] = useState(null)
    const [deleting, setDeleting] = useState(false)
    const [reloadKey, setReloadKey] = useState(0)

    useEffect(() => {
        if (!token) return
        let cancelled = false
        const load = async () => {
            try {
                const response = await fetch(`${API}/imports`, { headers: { Authorization: `Bearer ${token}` } })
                const data = await response.json()
                if (cancelled) return
                if (response.ok) {
                    setImports(data.imports || [])
                    setError('')
                } else {
                    setError(data.message || 'Could not load your statements')
                }
            } catch (err) {
                console.error('Loading statements failed:', err)
                if (!cancelled) setError('Network error while loading your statements')
            } finally {
                if (!cancelled) setLoading(false)
            }
        }
        load()
        return () => { cancelled = true }
    }, [token, refreshTrigger, reloadKey])

    const handleDownload = async (item) => {
        setDownloadingId(item.id)
        setError(await downloadReport(token, item))
        setDownloadingId(null)
    }

    const handleDelete = async () => {
        if (!toDelete) return
        setDeleting(true)
        setError('')
        try {
            const response = await fetch(`${API}/imports/${toDelete.id}`, {
                method: 'DELETE',
                headers: { Authorization: `Bearer ${token}` },
            })
            const data = await response.json()
            if (!response.ok) {
                setError(data.message || 'Could not delete this statement')
                return
            }
            setMessage(`Deleted ${toDelete.period} (${data.deleted_transactions} transactions).`)
            setToDelete(null)
            setReloadKey((k) => k + 1)
            onChanged?.()
        } catch (err) {
            console.error('Delete failed:', err)
            setError('Network error while deleting')
        } finally {
            setDeleting(false)
        }
    }

    // Uploads covering exactly the same dates with the same totals were probably saved twice.
    const isLikelyRepeat = (item) =>
        imports.some((other) => other.id !== item.id && other.id < item.id &&
            other.start_date === item.start_date && other.end_date === item.end_date &&
            other.count === item.count && other.spent === item.spent)

    return (
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6 mb-6">
            <div className="mb-4">
                <h2 className="text-lg font-semibold text-slate-900">Your statements</h2>
                <p className="text-sm text-slate-500">
                    Each upload you saved, with the dates it covers. Open one to see its analysis on the Dashboard, download a report, or delete it.
                </p>
            </div>

            {error && <p className="mb-3 text-sm text-red-600">{error}</p>}
            {message && <p className="mb-3 text-sm text-green-600">{message}</p>}

            {loading ? (
                <p className="text-sm text-slate-500">Loading…</p>
            ) : imports.length === 0 ? (
                <p className="text-sm text-slate-500">No statements saved yet. Upload one from the Dashboard to get started.</p>
            ) : (
                <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                    {imports.map((item) => (
                        <li key={item.id} className="flex flex-col gap-3 p-4 md:flex-row md:items-center">
                            <div className="flex-1 min-w-0">
                                <button
                                    onClick={() => onOpen?.(item.id)}
                                    className="text-left text-base font-semibold text-slate-900 hover:text-indigo-700 hover:underline"
                                >
                                    {item.period}
                                </button>
                                <p className="inline">
                                    {isLikelyRepeat(item) && (
                                        <span className="ml-2 rounded bg-amber-50 px-1.5 py-0.5 align-middle text-xs font-medium text-amber-700 ring-1 ring-amber-200">
                                            Looks like a repeat of another upload
                                        </span>
                                    )}
                                </p>
                                <p className="truncate text-sm text-slate-500" title={item.files.join(', ')}>
                                    {item.files.join(', ')}
                                    {item.imported_at && <> · saved {formatDay(item.imported_at)}</>}
                                </p>
                            </div>
                            <dl className="grid grid-cols-3 gap-4 text-sm md:w-72">
                                <div>
                                    <dt className="text-xs text-slate-500">Money out</dt>
                                    <dd className="font-medium text-slate-900">₹{formatINR(item.spent)}</dd>
                                </div>
                                <div>
                                    <dt className="text-xs text-slate-500">Money in</dt>
                                    <dd className="font-medium text-green-700">₹{formatINR(item.received)}</dd>
                                </div>
                                <div>
                                    <dt className="text-xs text-slate-500">Transactions</dt>
                                    <dd className="font-medium text-slate-900">{item.count}</dd>
                                </div>
                            </dl>
                            <div className="flex flex-wrap gap-2">
                                <button
                                    onClick={() => onOpen?.(item.id)}
                                    className="rounded-md bg-slate-900 px-3 py-1.5 text-sm font-medium text-white hover:bg-slate-700"
                                >
                                    View analysis
                                </button>
                                <button
                                    onClick={() => handleDownload(item)}
                                    disabled={downloadingId === item.id}
                                    className="rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:border-slate-500 disabled:text-slate-400"
                                >
                                    {downloadingId === item.id ? 'Preparing…' : 'Download'}
                                </button>
                                <button
                                    onClick={() => { setMessage(''); setToDelete(item) }}
                                    className="rounded-md border border-red-200 px-3 py-1.5 text-sm text-red-600 hover:border-red-400 hover:bg-red-50"
                                >
                                    Delete
                                </button>
                            </div>
                        </li>
                    ))}
                </ul>
            )}

            <ConfirmModal
                isOpen={!!toDelete}
                title="Delete this statement?"
                message={toDelete
                    ? `This removes the ${toDelete.statement_count ?? toDelete.count} transactions from ${toDelete.period} that this upload added. Your saved category rules${toDelete.manual_count ? ' and the expenses you added manually' : ''} are kept. This can't be undone.`
                    : ''}
                confirmText={deleting ? 'Deleting…' : 'Delete'}
                isDangerous
                onConfirm={handleDelete}
                onCancel={() => setToDelete(null)}
            />
        </div>
    )
}

export default StatementHistory
