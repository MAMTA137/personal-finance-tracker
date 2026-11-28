import { API_BASE_URL } from '../config'

// Downloads the Excel report for one saved statement upload.
// Returns an error message, or '' on success.
export async function downloadReport(token, item) {
    try {
        const response = await fetch(`${API_BASE_URL}/api/v1/imports/${item.id}/report`, {
            headers: { Authorization: `Bearer ${token}` },
        })
        if (!response.ok) {
            const data = await response.json().catch(() => ({}))
            return data.message || 'Could not create the report'
        }
        const blob = await response.blob()
        const disposition = response.headers.get('Content-Disposition') || ''
        const match = disposition.match(/filename="?([^";]+)"?/)
        const url = URL.createObjectURL(blob)
        const link = document.createElement('a')
        link.href = url
        link.download = match ? match[1] : `spending-report-${item.start_date}.xlsx`
        document.body.appendChild(link)
        link.click()
        link.remove()
        URL.revokeObjectURL(url)
        return ''
    } catch (err) {
        console.error('Report download failed:', err)
        return 'Network error while downloading the report'
    }
}
