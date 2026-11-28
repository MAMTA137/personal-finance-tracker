export const formatINR = (value) =>
    Number(value || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

export const formatDay = (iso) =>
    new Date(iso.length === 10 ? `${iso}T00:00:00` : iso)
        .toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
