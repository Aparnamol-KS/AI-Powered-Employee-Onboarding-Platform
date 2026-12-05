import apiClient from './apiClient'
import type { Employee, EmployeeCreateRequest, EmployeeUpdateRequest } from '../types/employee'

export async function getEmployees(): Promise<Employee[]> {
  const response = await apiClient.get<Employee[]>('/employees')
  if (!Array.isArray(response.data)) {
    throw new Error('The employee service returned an invalid response.')
  }

  return response.data
}

export async function createEmployee(request: EmployeeCreateRequest): Promise<Employee> {
  const response = await apiClient.post<Employee>('/employees', request)
  return response.data
}

export async function updateEmployee(
  employeeId: number,
  request: EmployeeUpdateRequest,
): Promise<Employee> {
  const response = await apiClient.patch<Employee>(`/employees/${employeeId}`, request)
  return response.data
}

export async function deleteEmployee(employeeId: number): Promise<void> {
  await apiClient.delete(`/employees/${employeeId}`)
}
