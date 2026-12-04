export type DocumentProcessingStatus = 'processing' | 'completed' | 'failed'

export type CompanyDocument = {
  id: number
  document_name: string
  media_type: string
  file_size: number | null
  status: DocumentProcessingStatus
  last_error: string | null
  uploaded_at: string
  updated_at: string
}
