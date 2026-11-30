import type { Employee } from '../../types/employee'

type EmployeeSelectorProps = {
  employees: Employee[]
  selectedEmployeeId: number | null
  onSelectEmployee: (employeeId: number) => void
}

export function EmployeeSelector({
  employees,
  selectedEmployeeId,
  onSelectEmployee,
}: EmployeeSelectorProps) {
  if (employees.length === 0) {
    return (
      <div className="rounded-xl border border-[#353943] bg-[#20232B] px-4 py-6 text-center text-sm text-[#A7ADBB]">
        No employees are available yet.
      </div>
    )
  }

  return (
    <ul className="scrollbar-hidden max-h-[min(45dvh,24rem)] space-y-2 overflow-y-auto pr-1">
      {employees.map((employee) => {
        const isSelected = employee.id === selectedEmployeeId

        return (
          <li key={employee.id}>
            <button
              type="button"
              aria-pressed={isSelected}
              onClick={() => onSelectEmployee(employee.id)}
              className={`w-full rounded-xl border px-4 py-3 text-left transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-300 ${
                isSelected
                  ? 'border-indigo-400/60 bg-indigo-400/10'
                  : 'border-[#353943] bg-[#20232B] hover:border-[#505665] hover:bg-[#252933]'
              }`}
            >
              <span className="flex items-center justify-between gap-2">
                <span className="block min-w-0 truncate text-sm font-semibold text-[#F1F3F8]">
                  {employee.name}
                </span>
                <span className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-medium ${employee.is_active ? 'bg-emerald-400/10 text-emerald-300' : 'bg-[#3A3F4A] text-[#A7ADBB]'}`}>
                  {employee.is_active ? 'Active' : 'Inactive'}
                </span>
              </span>
              <span className="mt-1 block truncate text-xs text-[#A7ADBB]">
                {employee.role} · {employee.department}
              </span>
            </button>
          </li>
        )
      })}
    </ul>
  )
}
