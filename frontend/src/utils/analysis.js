// Builds the same analysis the backend returns for a saved statement, from
// preview rows kept in the browser (used before / without signing in).

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

const parts = (iso) => {
    const [y, m, d] = iso.split('-').map(Number)
    return { y, m, d }
}

// "24 May – 24 Jun 2026", like the backend's period labels.
export function periodLabel(startIso, endIso) {
    const s = parts(startIso)
    const e = parts(endIso)
    if (startIso === endIso) return `${s.d} ${MONTHS[s.m - 1]} ${s.y}`
    if (s.y === e.y) return `${s.d} ${MONTHS[s.m - 1]} – ${e.d} ${MONTHS[e.m - 1]} ${e.y}`
    return `${s.d} ${MONTHS[s.m - 1]} ${s.y} – ${e.d} ${MONTHS[e.m - 1]} ${e.y}`
}

const ranked = (expenses, keyOf, limit) => {
    const spent = expenses.reduce((sum, t) => sum + t.amount, 0)
    const groups = new Map()
    expenses.forEach((t) => {
        const name = keyOf(t)
        const key = name.toUpperCase()
        const entry = groups.get(key) || { name, amount: 0, count: 0 }
        entry.amount += t.amount
        entry.count += 1
        groups.set(key, entry)
    })
    return [...groups.values()]
        .sort((a, b) => b.amount - a.amount)
        .slice(0, limit)
        .map((e) => ({
            ...e,
            amount: Math.round(e.amount * 100) / 100,
            share: spent ? Math.round((e.amount / spent) * 1000) / 10 : 0,
        }))
}

export function buildLocalAnalysis({ rows, files, colors }) {
    const dates = rows.map((r) => r.date).sort()
    const expenses = rows.filter((r) => r.type === 'expense')
    const sum = (list) => Math.round(list.reduce((s, r) => s + r.amount, 0) * 100) / 100
    return {
        id: null,
        local: true,
        files,
        start_date: dates[0],
        end_date: dates[dates.length - 1],
        period: periodLabel(dates[0], dates[dates.length - 1]),
        count: rows.length,
        spent: sum(expenses),
        received: sum(rows.filter((r) => r.type === 'income')),
        imported_at: null,
        by_category: ranked(expenses, (t) => t.category),
        top_payees: ranked(expenses, (t) => t.merchant, 10),
        colors,
        transactions: [...rows]
            .sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : b.id - a.id))
            .map((r) => ({
                id: r.id, date: r.date, merchant: r.merchant, description: r.description,
                category: r.category, type: r.type, amount: r.amount,
            })),
    }
}

// The unsaved analysis survives a page refresh, but only in this browser tab.
const STORAGE_KEY = 'unsavedAnalysis'

export function loadUnsaved() {
    try {
        const raw = sessionStorage.getItem(STORAGE_KEY)
        return raw ? JSON.parse(raw) : null
    } catch {
        return null
    }
}

export function storeUnsaved(value) {
    try {
        if (value) sessionStorage.setItem(STORAGE_KEY, JSON.stringify(value))
        else sessionStorage.removeItem(STORAGE_KEY)
    } catch {
        // Storage can be unavailable (private mode); the analysis still works until the tab closes.
    }
}
