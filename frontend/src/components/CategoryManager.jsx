import { useState, useEffect } from 'react'
import { API_BASE_URL } from '../config'

const CategoryManager = ({ token, onCategoryAdded, refreshTrigger = 0 }) => {
    const [categories, setCategories] = useState([])
    const [formData, setFormData] = useState({
        name: '',
        description: '',
        color: '#3498db'
    })
    const [loading, setLoading] = useState(false)
    const [error, setError] = useState('')
    const [success, setSuccess] = useState('')
    const [showForm, setShowForm] = useState(false)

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
                    setCategories(data.categories)
                }
            } catch (error) {
                console.error('Error fetching categories:', error)
            }
        }
        fetchCategories()
    }, [token, refreshTrigger])

    const handleChange = (e) => {
        const { name, value } = e.target
        setFormData({
            ...formData,
            [name]: value
        })
    }

    const handleSubmit = async (e) => {
        e.preventDefault()
        setLoading(true)
        setError('')
        setSuccess('')

        if (!formData.name) {
            setError('Category name is required')
            setLoading(false)
            return
        }

        if (!token) {
            setError('You must be logged in to create a category.')
            setLoading(false)
            return
        }

        try {
            const response = await fetch(`${API_BASE_URL}/api/v1/categories`, {
                method: 'POST',
                headers: {
                    'Authorization': `Bearer ${token}`,
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify(formData)
            })

            const data = await response.json()

            if (response.ok) {
                setSuccess('Category created successfully!')
                setCategories([...categories, data.category])
                setFormData({
                    name: '',
                    description: '',
                    color: '#3498db'
                })
                setShowForm(false)
                if (onCategoryAdded) {
                    onCategoryAdded()
                }
                setTimeout(() => setSuccess(''), 3000)
            } else {
                setError(data.message || 'Failed to create category')
            }
        } catch {
            setError('Network error. Please try again.')
        }

        setLoading(false)
    }

    return (
        <div className="bg-white p-6 rounded-lg shadow-md border border-slate-200 mb-6">
            <div className="flex justify-between items-center mb-4">
                <h3 className="text-xl font-semibold text-slate-900">Categories</h3>
                <button
                    onClick={() => setShowForm(!showForm)}
                    className="px-3 py-1 bg-slate-900 text-white text-sm rounded-md hover:bg-slate-700 transition"
                >
                    {showForm ? 'Cancel' : '+ Add Category'}
                </button>
            </div>

            {showForm && (
                <form onSubmit={handleSubmit} className="mb-4 p-4 bg-slate-50 rounded-lg border border-slate-200 space-y-3">
                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">
                            Category Name *
                        </label>
                        <input
                            type="text"
                            name="name"
                            value={formData.name}
                            onChange={handleChange}
                            placeholder="e.g., Food, Transport, Entertainment"
                            className="w-full px-3 py-2 border border-slate-300 rounded-md bg-white text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-400 focus:border-slate-400"
                        />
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
                            placeholder="Optional description"
                            className="w-full px-3 py-2 border border-slate-300 rounded-md bg-white text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-400 focus:border-slate-400"
                        />
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">
                            Color
                        </label>
                        <div className="flex gap-2">
                            <input
                                type="color"
                                name="color"
                                value={formData.color}
                                onChange={handleChange}
                                className="w-12 h-10 rounded-md cursor-pointer border border-slate-300"
                            />
                            <span className="text-sm text-slate-600 self-center">{formData.color}</span>
                        </div>
                    </div>

                    {error && (
                        <div className="text-red-600 text-sm bg-red-50 p-2 rounded-md border border-red-200">
                            {error}
                        </div>
                    )}

                    {success && (
                        <div className="text-green-600 text-sm bg-green-50 p-2 rounded-md border border-green-200">
                            {success}
                        </div>
                    )}

                    <button
                        type="submit"
                        disabled={loading}
                        className="w-full bg-slate-900 hover:bg-slate-700 disabled:opacity-50 disabled:cursor-not-allowed text-white font-medium py-2 px-4 rounded-md transition"
                    >
                        {loading ? 'Creating...' : 'Create Category'}
                    </button>
                </form>
            )}

            {/* Your Categories */}
            <div>
                <h4 className="text-sm font-semibold text-slate-700 mb-3">Your Categories</h4>
                <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                    {categories.length === 0 ? (
                        <div className="col-span-full text-center text-slate-500 py-4 text-sm">
                            No categories yet. Select from predefined categories in the Add New Expense form!
                        </div>
                    ) : (
                        categories.map(category => (
                            <div
                                key={category.id}
                                className="p-3 rounded-md border-2 text-center"
                                style={{ borderColor: category.color, backgroundColor: `${category.color}10` }}
                            >
                                <div className="text-sm font-medium text-slate-900">{category.name}</div>
                                {category.description && (
                                    <div className="text-xs text-slate-600 mt-1">{category.description}</div>
                                )}
                            </div>
                        ))
                    )}
                </div>
            </div>
        </div>
    )
}

export default CategoryManager
