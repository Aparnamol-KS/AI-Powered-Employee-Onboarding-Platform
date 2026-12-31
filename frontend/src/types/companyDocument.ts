export type DocumentVisibility = "company" | "management" | "admin"

export type DocumentProcessingStatus = 'processing' | 'completed' | 'failed'

export type CompanyDocument = {
  id: number
  document_name: string
  media_type: string
  file_size: number | null
  status: DocumentProcessingStatus
  visibility: DocumentVisibility | null
  last_error: string | null
  uploaded_at: string
  updated_at: string
}
