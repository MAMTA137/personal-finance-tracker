// Reads a JSON response, turning non-JSON server errors (e.g. a hosting
// platform's plain-text "server error" page) into a readable message.
export async function readJson(response) {
    try {
        return await response.json()
    } catch {
        return {
            message: response.ok
                ? 'Unexpected response from the server.'
                : `The server had a problem (error ${response.status}). Please try again in a minute.`,
        }
    }
}
