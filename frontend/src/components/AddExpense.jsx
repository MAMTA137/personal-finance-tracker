import { useState, useEffect } from 'react'
import { API_BASE_URL } from '../config'

const PREDEFINED_CATEGORIES = [
    { name: 'Food', description: 'Food and dining', color: '#e74c3c' },
    { name: 'Transport', description: 'Transportation and travel', color: '#3498db' },
    { name: 'Entertainment', description: 'Movies, games, activities', color: '#9b59b6' },
    { name: 'Utilities', description: 'Bills and utilities', color: '#f39c12' },
    { name: 'Shopping', description: 'Clothing and shopping', color: '#e91e63' },
    { name: 'Health', description: 'Medical and fitness', color: '#2ecc71' },
    { name: 'Education', description: 'Learning and courses', color: '#34495e' },
    { name: 'Other', description: 'Miscellaneous expenses', color: '#95a5a6' },
]

const AddExpense = ({ token, onExpenseAdded, onCategoryAdded, refreshTrigger = 0 }) => {
    const [categories, setCategories] = useState([])
    const [formData, setFormData] = useState({
        amount: '',
        description: '',
        category_id: '',
        date: new Date().toISOString().split('T')[0]
    })
    const [loading, setLoading] = useState(false)
    const [error, setError] = useState('')
    const [success, setSuccess] = useState('')
    const [categoryError, setCategoryError] = useState('')

    useEffect(() => {
        if (!token) return
        const fetchCategories = async () => {
            try {
                const response = await fetch(`${API_BASE_URL}/api/v1/categories`, {
                    method: 'GET',
                    headers: {
                        'Authorization': `Bearer ${token}`,
                        'Content-Type': 'application/json'
                    }
                })

                if (response.ok) {
                    const data = await response.json()
                    setCategories(data.categories || [])
                    setCategoryError('')
                } else {
                    const errorData = await response.json()
                    setCategoryError(errorData.message || 'Failed to load categories')
                    console.error('Failed to fetch categories:', response.status, errorData)
                }
            } catch (error) {
                setCategoryError('Error loading categories: ' + error.message)
                console.error('Error fetching categories:', error)
            }
        }
        fetchCategories()
    }, [token, refreshTrigger])

    const handleChange = (e) => {
        const { name, value } = e.target

        // Check if selected category is a predefined one that needs to be added first
        if (name === 'category_id' && value.startsWith('predefined_')) {
            const predefinedName = value.replace('predefined_', '')
            const predefinedCat = PREDEFINED_CATEGORIES.find(cat => cat.name === predefinedName)
            if (predefinedCat) {
                addPredefinedCategory(predefinedCat)
                return
            }
        }

        setFormData({
            ...formData,
            [name]: value
        })
    }

    const addPredefinedCategory = async (predefinedCat) => {
        if (!token) {
            setError('You must be logged in to add a category.')
            return
        }

        try {
            const response = await fetch(`${API_BASE_URL}/api/v1/categories`, {
                method: 'POST',
                headers: {
                    'Authorization': `Bearer ${token}`,
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify(predefinedCat)
            })

            const data = await response.json()

            if (response.ok) {
                setCategories([...categories, data.category])
                setFormData({
                    ...formData,
                    category_id: data.category.id
                })
                onCategoryAdded?.()
            } else {
                setError(data.message || 'Failed to add category')
            }
        } catch {
            setError('Network error. Please try again.')
        }
    }

    const handleSubmit = async (e) => {
        e.preventDefault()
        setLoading(true)
        setError('')
        setSuccess('')

        if (!formData.amount || !formData.description || !formData.category_id) {
            setError('Please fill in all required fields')
            setLoading(false)
            return
        }

        if (!token) {
            setError('You must be logged in to add an expense.')
            setLoading(false)
            return
        }

        try {
            const response = await fetch(`${API_BASE_URL}/api/v1/expenses`, {
                method: 'POST',
                headers: {
                    'Authorization': `Bearer ${token}`,
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    amount: parseFloat(formData.amount),
                    description: formData.description,
                    category_id: parseInt(formData.category_id),
                    date: formData.date
                })
            })

            const data = await response.json()

            if (response.ok) {
                setSuccess('Expense added successfully!')
                setFormData({
                    amount: '',
                    description: '',
                    category_id: '',
                    date: new Date().toISOString().split('T')[0]
                })
                if (onExpenseAdded) {
                    onExpenseAdded(data.expense)
                }
                setTimeout(() => setSuccess(''), 3000)
            } else {
                setError(data.message || 'Failed to add expense')
            }
        } catch {
            setError('Network error. Please try again.')
        }

        setLoading(false)
    }

    return (
        <div className="bg-white p-6 rounded-lg shadow-md border border-slate-200 mb-6">
            <h3 className="text-xl font-semibold text-slate-900 mb-4">Add New Expense</h3>
            
            <form onSubmit={handleSubmit} className="space-y-4">
                <div className="grid grid-cols-2 gap-4">
                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">
                            Amount (₹)
                        </label>
                        <input
                            type="number"
                            name="amount"
                            step="0.01"
                            value={formData.amount}
                            onChange={handleChange}
                            placeholder="Enter amount"
                            className="w-full px-3 py-2 border border-slate-300 rounded-md bg-white text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-400 focus:border-slate-400"
                        />
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">
                            Date
                        </label>
                        <input
                            type="date"
                            name="date"
                            value={formData.date}
                            onChange={handleChange}
                            className="w-full px-3 py-2 border border-slate-300 rounded-md bg-white text-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-400 focus:border-slate-400"
                        />
                    </div>
                </div>

                <div>
                    <label className="block text-sm font-medium text-slate-700 mb-1">
                        Category
                    </label>
                    {categoryError ? (
                        <div className="text-red-600 text-sm bg-red-50 p-3 rounded-md border border-red-200">
                            {categoryError}
                        </div>
                    ) : (
                        <select
                            name="category_id"
                            value={formData.category_id}
                            onChange={handleChange}
                            className="w-full px-3 py-2 border border-slate-300 rounded-md bg-white text-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-400 focus:border-slate-400"
                        >
                            <option value="">Select a category</option>
                            {categories.length > 0 && (
                                <optgroup label="Your Categories">
                                    {categories.map(category => (
                                        <option key={category.id} value={category.id}>
                                            {category.name}
                                        </option>
                                    ))}
                                </optgroup>
                            )}
                            {(() => {
                                const availablePredefined = PREDEFINED_CATEGORIES.filter(
                                    pred => !categories.some(cat => cat.name.toLowerCase() === pred.name.toLowerCase())
                                )
                                return availablePredefined.length > 0 && (
                                    <optgroup label="Available Categories">
                                        {availablePredefined.map(pred => (
                                            <option key={pred.name} value={`predefined_${pred.name}`}>
                                                {pred.name}
                                            </option>
                                        ))}
                                    </optgroup>
                                )
                            })()}
                        </select>
                    )}
                </div>

                <div>
                    <label className="block text-sm font-medium text-slate-700 mb-1">
                        Description
                    </label>
                    <input
                        type="text"
                        name="description"
                        value={formData.description}
                        onChange={handleChange}
                        placeholder="Enter description"
                        className="w-full px-3 py-2 border border-slate-300 rounded-md bg-white text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-400 focus:border-slate-400"
                    />
                </div>

                {error && (
                    <div className="text-red-600 text-sm bg-red-50 p-3 rounded-md border border-red-200">
                        {error}
                    </div>
                )}

                {success && (
                    <div className="text-green-600 text-sm bg-green-50 p-3 rounded-md border border-green-200">
                        {success}
                    </div>
                )}

                <button
                    type="submit"
                    disabled={loading}
                    className="w-full bg-slate-900 hover:bg-slate-700 disabled:opacity-50 disabled:cursor-not-allowed text-white font-medium py-2 px-4 rounded-md transition duration-200"
                >
                    {loading ? 'Adding...' : 'Add Expense'}
                </button>
            </form>
        </div>
    )
}

export default AddExpense
