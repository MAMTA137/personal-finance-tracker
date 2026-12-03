import { useState, useEffect } from 'react'
import ConfirmModal from './ConfirmModal'
import { API_BASE_URL } from '../config'

const ExpenseList = ({ token, refreshTrigger, onExpenseDeleted, onExpenseUpdated }) => {
    const [expenses, setExpenses] = useState([])
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState('')
    const [notice, setNotice] = useState('')
    const [editingId, setEditingId] = useState(null)
    const [editData, setEditData] = useState({})
    const [confirmModal, setConfirmModal] = useState({ isOpen: false, expenseId: null })

    useEffect(() => {
        if (!token) return
        const fetchExpenses = async () => {
            try {
                const response = await fetch(`${API_BASE_URL}/api/v1/expenses`, {
                    method: 'GET',
                    headers: {
                        'Authorization': `Bearer ${token}`,
                        'Content-Type': 'application/json'
                    }
                })

                if (response.ok) {
                    const data = await response.json()
                    setExpenses(data.expenses)
                    setError('')
                } else {
                    setError('Failed to fetch expenses')
                }
            } catch (error) {
                setError('Network error. Please try again.')
                console.error('Error fetching expenses:', error)
            }
            setLoading(false)
        }
        fetchExpenses()
    }, [token, refreshTrigger])

    const handleDelete = (expenseId) => {
        setConfirmModal({ isOpen: true, expenseId })
    }

    const confirmDelete = async () => {
        const expenseId = confirmModal.expenseId
        setConfirmModal({ isOpen: false, expenseId: null })

        if (!token) {
            setError('You must be logged in to delete expenses.')
            return
        }

        try {
            const response = await fetch(`${API_BASE_URL}/api/v1/expenses/${expenseId}`, {
                method: 'DELETE',
                headers: {
                    'Authorization': `Bearer ${token}`,
                    'Content-Type': 'application/json'
                }
            })

            if (response.ok) {
                setExpenses(expenses.filter(e => e.id !== expenseId))
                if (onExpenseDeleted) {
                    onExpenseDeleted()
                }
            } else {
                setError('Failed to delete expense')
            }
        } catch (error) {
            setError('Network error. Please try again.')
            console.error('Error deleting expense:', error)
        }
    }

    const cancelDelete = () => {
        setConfirmModal({ isOpen: false, expenseId: null })
    }

    const handleEdit = (expense) => {
        setEditingId(expense.id)
        setEditData({
            amount: expense.amount,
            description: expense.description,
            category_id: expense.category_id,
            date: expense.date.split('T')[0]
        })
    }

    const handleSaveEdit = async (expenseId) => {
        if (!token) {
            setError('You must be logged in to update expenses.')
            return
        }

        try {
            const response = await fetch(`${API_BASE_URL}/api/v1/expenses/${expenseId}`, {
                method: 'PUT',
                headers: {
                    'Authorization': `Bearer ${token}`,
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    amount: parseFloat(editData.amount),
                    description: editData.description,
                    category_id: parseInt(editData.category_id),
                    date: editData.date
                })
            })

            if (response.ok) {
                const data = await response.json()
                setExpenses(expenses.map(e => e.id === expenseId ? data.expense : e))
                setEditingId(null)
                setEditData({})
                setNotice(data.rule_learned
                    ? `Saved. Future uploads will put this payee in "${data.expense.category?.name}" automatically.`
                    : '')
                onExpenseUpdated?.()
            } else {
                setError('Failed to update expense')
            }
        } catch (error) {
            setError('Network error. Please try again.')
            console.error('Error updating expense:', error)
        }
    }

    const handleCancel = () => {
        setEditingId(null)
        setEditData({})
    }

    const getTotalExpenses = () => {
        return expenses.reduce((sum, expense) => sum + expense.amount, 0).toFixed(2)
    }

    if (loading && expenses.length === 0) {
        return <div className="text-center text-slate-500">Loading expenses...</div>
    }

    return (
        <div className="space-y-4">
            <ConfirmModal
                isOpen={confirmModal.isOpen}
                title="Delete Expense"
                message="Are you sure you want to delete this expense? This action cannot be undone."
                confirmText="Delete"
                cancelText="Cancel"
                onConfirm={confirmDelete}
                onCancel={cancelDelete}
                isDangerous={true}
            />
            {/* Summary Card */}
            <div className="bg-gradient-to-r from-slate-700 to-slate-900 p-6 rounded-lg shadow-lg text-white">
                <h3 className="text-sm font-medium text-slate-200 mb-1">Total Expenses</h3>
                <p className="text-3xl font-bold">₹{getTotalExpenses()}</p>
                <p className="text-xs text-slate-300 mt-2">{expenses.length} transactions</p>
            </div>

            {/* Expenses List */}
            <div className="bg-white rounded-lg shadow-md border border-slate-200 overflow-hidden">
                <div className="overflow-x-auto">
                    <table className="w-full">
                        <thead>
                            <tr className="bg-slate-50 border-b border-slate-200">
                                <th className="px-6 py-3 text-left text-xs font-medium text-slate-700 uppercase tracking-wider">Date</th>
                                <th className="px-6 py-3 text-left text-xs font-medium text-slate-700 uppercase tracking-wider">Description</th>
                                <th className="px-6 py-3 text-left text-xs font-medium text-slate-700 uppercase tracking-wider">Category</th>
                                <th className="px-6 py-3 text-right text-xs font-medium text-slate-700 uppercase tracking-wider">Amount</th>
                                <th className="px-6 py-3 text-center text-xs font-medium text-slate-700 uppercase tracking-wider">Actions</th>
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-200">
                            {expenses.length === 0 ? (
                                <tr>
                                    <td colSpan="5" className="text-center py-8 text-slate-500">
                                        No expenses yet. Add your first expense to get started!
                                    </td>
                                </tr>
                            ) : (
                                expenses.map(expense => (
                                    <tr key={expense.id} className="hover:bg-slate-50 transition">
                                        {editingId === expense.id ? (
                                            <>
                                                <td className="px-6 py-4">
                                                    <input
                                                        type="date"
                                                        value={editData.date || ''}
                                                        onChange={(e) => setEditData({...editData, date: e.target.value})}
                                                        className="px-2 py-1 border border-slate-300 rounded text-sm w-full"
                                                    />
                                                </td>
                                                <td className="px-6 py-4">
                                                    <input
                                                        type="text"
                                                        value={editData.description || ''}
                                                        onChange={(e) => setEditData({...editData, description: e.target.value})}
                                                        className="px-2 py-1 border border-slate-300 rounded text-sm w-full"
                                                    />
                                                </td>
                                                <td className="px-6 py-4">
                                                    <span className="text-sm text-slate-600">{expense.category?.name || 'N/A'}</span>
                                                </td>
                                                <td className="px-6 py-4 text-right">
                                                    <input
                                                        type="number"
                                                        step="0.01"
                                                        value={editData.amount || ''}
                                                        onChange={(e) => setEditData({...editData, amount: e.target.value})}
                                                        className="px-2 py-1 border border-slate-300 rounded text-sm w-full text-right"
                                                    />
                                                </td>
                                                <td className="px-6 py-4 text-center">
                                                    <button
                                                        onClick={() => handleSaveEdit(expense.id)}
                                                        className="text-green-600 hover:text-green-700 text-sm font-medium mr-2"
                                                    >
                                                        Save
                                                    </button>
                                                    <button
                                                        onClick={handleCancel}
                                                        className="text-slate-600 hover:text-slate-700 text-sm font-medium"
                                                    >
                                                        Cancel
                                                    </button>
                                                </td>
                                            </>
                                        ) : (
                                            <>
                                                <td className="px-6 py-4 text-sm text-slate-600">
                                                    {new Date(expense.date).toLocaleDateString()}
                                                </td>
                                                <td className="px-6 py-4 text-sm text-slate-900 font-medium">
                                                    {expense.description}
                                                </td>
                                                <td className="px-6 py-4 text-sm text-slate-600">
                                                    <span className="inline-block px-2 py-1 rounded-full text-xs font-medium"
                                                        style={{
                                                            backgroundColor: expense.category?.color ? `${expense.category.color}20` : '#f3f4f6',
                                                            color: expense.category?.color || '#6b7280'
                                                        }}>
                                                        {expense.category?.name || 'N/A'}
                                                    </span>
                                                </td>
                                                <td className="px-6 py-4 text-right text-sm font-semibold text-slate-900">
                                                    ₹{expense.amount.toFixed(2)}
                                                </td>
                                                <td className="px-6 py-4 text-center">
                                                    <button
                                                        onClick={() => handleEdit(expense)}
                                                        className="text-blue-600 hover:text-blue-700 text-sm font-medium mr-3"
                                                    >
                                                        Edit
                                                    </button>
                                                    <button
                                                        onClick={() => handleDelete(expense.id)}
                                                        className="text-red-600 hover:text-red-700 text-sm font-medium"
                                                    >
                                                        Delete
                                                    </button>
                                                </td>
                                            </>
                                        )}
                                    </tr>
                                ))
                            )}
                        </tbody>
                    </table>
                </div>
            </div>

            {notice && (
                <div className="mt-3 text-green-700 text-sm bg-green-50 p-3 rounded-md border border-green-200">
                    {notice}
                </div>
            )}
            {error && (
                <div className="text-red-600 text-sm bg-red-50 p-3 rounded-md border border-red-200">
                    {error}
                </div>
            )}
        </div>
    )
}

export default ExpenseList
