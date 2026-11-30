import apiClient from './apiClient'
import type { Employee } from '../types/employee'

export async function getEmployees(): Promise<Employee[]> {
  const response = await apiClient.get<Employee[]>('/employees')
  if (!Array.isArray(response.data)) {
    throw new Error('The employee service returned an invalid response.')
  }

  return response.data
}
