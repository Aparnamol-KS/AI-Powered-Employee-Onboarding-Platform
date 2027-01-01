type EmployeeLoadStateProps = {
    loading: boolean
    error: string
    retry: () => Promise<void>
}

export default function EmployeeLoadState({ loading, error, retry }: EmployeeLoadStateProps) {
    if (loading) return <p role="status" className="text-sm text-gray-400">Loading your employee information…</p>

    return (
        <div className="rounded-2xl border border-white/10 bg-[#1b1e26] p-6">
            <p role="alert" className="text-sm text-red-300">{error}</p>
            <button type="button" onClick={() => void retry()} className="mt-4 rounded-lg bg-indigo-600 px-4 py-2 text-sm text-white hover:bg-indigo-500">
                Retry
            </button>
        </div>
    )
}
