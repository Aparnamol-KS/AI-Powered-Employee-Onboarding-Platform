import apiClient from './apiClient'
import type { CompanyDocument, DocumentVisibility } from '../types/companyDocument'

export async function getCompanyDocuments(): Promise<CompanyDocument[]> {
  const response = await apiClient.get<CompanyDocument[]>('/admin/documents')
  return response.data
}

export async function uploadCompanyDocument(
  file: File,
  visibility: DocumentVisibility,
  onProgress?: (percentage: number) => void,
): Promise<CompanyDocument> {
  const body = new FormData()
  body.append('file', file)
  body.append('visibility', visibility)
  const response = await apiClient.post<CompanyDocument>('/admin/documents', body, {
    onUploadProgress: (event) => {
      if (event.total && onProgress) {
        onProgress(Math.round((event.loaded / event.total) * 100))
      }
    },
  })
  return response.data
}

export async function deleteCompanyDocument(documentId: number): Promise<void> {
  await apiClient.delete(`/admin/documents/${documentId}`)
}

export async function rebuildCompanyIndex(): Promise<void> {
  await apiClient.post('/admin/documents/rebuild')
}
