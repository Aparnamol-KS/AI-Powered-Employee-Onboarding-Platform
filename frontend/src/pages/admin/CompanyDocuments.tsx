import axios from 'axios'
import { useEffect, useRef, useState, type ChangeEvent } from 'react'
import {
  deleteCompanyDocument,
  getCompanyDocuments,
  rebuildCompanyIndex,
  uploadCompanyDocument,
} from '../../services/companyDocumentApi'
import type { CompanyDocument, DocumentVisibility } from '../../types/companyDocument'

const MAX_FILE_SIZE = 10 * 1024 * 1024
const ALLOWED_EXTENSIONS = ['.pdf', '.docx', '.txt']

function errorMessage(error: unknown, fallback: string): string {
  if (axios.isAxiosError<{ detail?: string }>(error)) {
    const detail = error.response?.data?.detail
    if (typeof detail === 'string') return detail
  }
  return fallback
}

function formatSize(size: number | null): string {
  if (size === null) return 'Not stored'
  return size < 1024 * 1024
    ? `${Math.max(1, Math.round(size / 1024))} KB`
    : `${(size / (1024 * 1024)).toFixed(1)} MB`
}

export default function CompanyDocuments() {
  const [documents, setDocuments] = useState<CompanyDocument[]>([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [progress, setProgress] = useState<number | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [retry, setRetry] = useState(0)
  const [visibility, setVisibility] = useState<DocumentVisibility | ''>('')
  const fileInput = useRef<HTMLInputElement>(null)

  useEffect(() => {
    let active = true

    getCompanyDocuments()
      .then((items) => {
        if (active) setDocuments(items)
      })
      .catch((reason: unknown) => {
        if (active) {
          setError(errorMessage(reason, 'Could not load company documents.'))
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [retry])

  async function submitFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    if (!file || !visibility) return
    setError('')
    setNotice('')
    const extension = `.${file.name.split('.').pop()?.toLowerCase() ?? ''}`
    if (!ALLOWED_EXTENSIONS.includes(extension)) {
      setError('Choose a PDF, DOCX, or TXT document.')
      event.target.value = ''
      return
    }
    if (file.size === 0 || file.size > MAX_FILE_SIZE) {
      setError('Choose a non-empty file no larger than 10 MB.')
      event.target.value = ''
      return
    }

    setBusy(true)
    setProgress(0)
    try {
      const saved = await uploadCompanyDocument(file, visibility, setProgress)
      setDocuments((current) => [saved, ...current.filter((item) => item.id !== saved.id)])
      setNotice(`“${saved.document_name}” is ready for Knowledge Assistant searches.`)
    } catch (reason: unknown) {
      setError(errorMessage(reason, 'Could not confirm the document update. Refresh the document list before retrying.'))
      try {
        setDocuments(await getCompanyDocuments())
      } catch {
        // Keep the upload failure visible even if the follow-up list refresh fails.
      }
    } finally {
      setBusy(false)
      setProgress(null)
      event.target.value = ''
    }
  }

  async function rebuildIndex() {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await rebuildCompanyIndex()
      setNotice('The knowledge index was rebuilt.')
    } catch (reason: unknown) {
      setError(errorMessage(reason, 'Could not rebuild the knowledge index.'))
    } finally {
      setBusy(false)
    }
  }

  async function removeDocument(document: CompanyDocument) {
    if (!window.confirm(`Delete “${document.document_name}” from the company knowledge base?`)) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await deleteCompanyDocument(document.id)
      setDocuments((current) => current.filter((item) => item.id !== document.id))
      setNotice(`“${document.document_name}” was removed from company knowledge.`)
    } catch (reason: unknown) {
      setError(errorMessage(reason, 'The document could not be deleted. Please try again.'))
    } finally {
      setBusy(false)
    }
  }

  const audienceLabel: Record<DocumentVisibility, string> = {
    company: 'All eligible users',
    management: 'Managers and admins',
    admin: 'Admins only',
  }
  const statusLabel: Record<CompanyDocument['status'], string> = {
    processing: 'Processing',
    completed: 'Available',
    failed: 'Failed',
  }

  return (
    <section className="scrollbar-hidden mx-auto h-full min-h-0 w-full max-w-5xl space-y-6 overflow-y-auto pb-8" aria-labelledby="company-documents-title">
      <header>
        <h1 id="company-documents-title" className="text-2xl font-semibold text-[#F1F3F8]">Company Documents</h1>
        <p className="mt-1 text-sm text-[#A7ADBB]">Manage files used by the Knowledge Assistant. Uploading a file with the same name replaces its managed version.</p>
      </header>

      {error && <div className="rounded-lg border border-rose-400/30 bg-rose-950/30 p-4 text-sm text-rose-200" role="alert"><p>{error}</p><button
        type="button"
        onClick={() => {
          setLoading(true)
          setError('')
          setRetry((attempt) => attempt + 1)
        }}
        className="mt-2 underline"
      >
        Reload documents
      </button></div>}

      {notice && <p className="rounded-lg border border-emerald-400/20 bg-emerald-950/20 p-3 text-sm text-emerald-200" role="status">{notice}</p>}

      <section className="rounded-xl border border-[#353943] bg-[#20232B] p-5" aria-label="Upload company document">
        <h2 className="font-medium text-[#F1F3F8]">Upload or replace a document</h2>
        <p className="mt-1 text-sm text-[#A7ADBB]">Supported formats: PDF, DOCX, and UTF-8 TXT. Maximum size: 10 MB.</p>
        <label className="mt-4 block text-sm text-[#D4D8E1]">
          Document audience
          <select
            value={visibility}
            onChange={(event) => setVisibility(event.target.value as DocumentVisibility | '')}
            disabled={busy}
            className="ml-3 rounded border border-[#353943] bg-[#20232B] p-2"
          >
            <option value="">Choose an audience</option>
            {Object.entries(audienceLabel).map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
        </label>
        <input
          ref={fileInput}
          type="file"
          accept=".pdf,.docx,.txt,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain"
          onChange={(event) => void submitFile(event)}
          disabled={busy || !visibility}
          aria-label="Choose a company document"
          className="mt-4 block w-full text-sm text-[#D4D8E1] file:mr-3 file:rounded-lg file:border-0 file:bg-indigo-500 file:px-4 file:py-2 file:font-medium file:text-white hover:file:bg-indigo-400 disabled:opacity-60"
        />
        {busy && progress !== null && <p className="mt-3 text-xs text-[#A7ADBB]" role="status">Uploading and indexing… {progress}%</p>}
      </section>

      <section className="rounded-xl border border-[#353943] bg-[#20232B] p-5" aria-labelledby="document-list-title">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="document-list-title" className="font-medium text-[#F1F3F8]">Managed documents</h2>
          <button
            type="button"
            onClick={() => void rebuildIndex()}
            disabled={busy}
            className="rounded-lg border border-[#454B58] px-3 py-1.5 text-xs text-[#D4D8E1] disabled:opacity-50"
          >
            Rebuild knowledge index
          </button>
        </div>
        {loading ? <p className="py-6 text-sm text-[#A7ADBB]" role="status">Loading documents…</p> : documents.length === 0 ? (
          <p className="py-6 text-sm text-[#A7ADBB]">No administrator-managed documents yet. Existing built-in knowledge documents are unaffected.</p>
        ) : (
          <ul className="mt-4 divide-y divide-[#353943]">
            {documents.map((document) => (
              <li key={document.id} className="flex flex-wrap items-center justify-between gap-4 py-4 first:pt-1 last:pb-1">
                <div className="min-w-0 flex-1">
                  <p className="break-words text-sm font-medium text-[#F1F3F8]">{document.document_name}</p>
                  <p className="mt-1 text-xs text-[#858C9A]">{document.media_type} · {formatSize(document.file_size)} · Uploaded {new Date(document.uploaded_at).toLocaleDateString()}</p>
                  <p className="mt-1 text-xs text-[#A7ADBB]">
                    {document.visibility ? audienceLabel[document.visibility] : 'Hidden until an audience is assigned'}
                  </p>
                  {document.last_error && <p className="mt-1 text-xs text-amber-200">{document.last_error}</p>}
                </div>
                <div className="flex items-center gap-3">
                  <span className={`rounded-full px-2.5 py-1 text-xs ${document.status === 'completed' ? 'bg-emerald-400/10 text-emerald-300' : document.status === 'failed' ? 'bg-rose-400/10 text-rose-200' : 'bg-amber-400/10 text-amber-200'}`}>{statusLabel[document.status]}</span>
                  <button type="button" onClick={() => void removeDocument(document)} disabled={busy} className="rounded-lg border border-[#454B58] px-3 py-1.5 text-xs text-[#D4D8E1] hover:border-rose-400/50 hover:text-rose-200 disabled:opacity-50">Delete</button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </section>
  )
}
