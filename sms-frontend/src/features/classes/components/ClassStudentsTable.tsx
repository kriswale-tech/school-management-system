import { Table, TableWrapper } from '@/components/shared'
import ActionButton from '@/components/ui/ActionButton'
import AvatarComponent from '@/components/ui/AvatarComponent'
import StudentStatusBadges from '@/features/students/components/StudentStatusBadges'
import dayjs from '@/lib/dayjs'
import { useNavigate } from 'react-router-dom'
import type { ClassStudent } from '../types'

type ClassStudentsTableProps = {
  students?: ClassStudent[]
  isLoading?: boolean
  onUnassignStudent?: (_student: ClassStudent) => void
  selectable?: boolean
  selectedIds?: string[]
  onToggleStudent?: (_studentId: string) => void
  onToggleAll?: () => void
}

const formatAdmissionDate = (value: string) => {
  const date = dayjs(value)
  return date.isValid() ? date.format('DD MMM YYYY') : '-'
}

const ClassStudentsTable = ({
  students = [],
  isLoading = false,
  onUnassignStudent,
  selectable = false,
  selectedIds = [],
  onToggleStudent,
  onToggleAll,
}: ClassStudentsTableProps) => {
  const navigate = useNavigate()
  const showUnassign = Boolean(onUnassignStudent)
  const selectableStudents = students.filter((student) => !student.is_graduated)
  const allSelected = selectableStudents.length > 0
    && selectableStudents.every((student) => selectedIds.includes(student.id))

  return (
    <TableWrapper
      isLoading={isLoading}
      isEmpty={!isLoading && students.length === 0}
      emptyState={{
        title: showUnassign ? 'No students in this group' : 'No students in this class',
        description: showUnassign
          ? 'Assign students to this subject group to see them here.'
          : 'Students enrolled in this class will appear here.',
        icon: 'hugeicons:student',
      }}
      skeletonColumns={3}
      variant="form-field"
    >
      <Table>
        <Table.Head>
          <Table.Row className="border-b-0">
            {selectable ? (
              <Table.HeaderCell className="w-10">
                <input
                  type="checkbox"
                  aria-label="Select all pupils who can graduate"
                  checked={allSelected}
                  disabled={selectableStudents.length === 0}
                  onChange={() => onToggleAll?.()}
                  className="size-4 cursor-pointer accent-sky-700"
                />
              </Table.HeaderCell>
            ) : null}
            <Table.HeaderCell>Student</Table.HeaderCell>
            <Table.HeaderCell>Date Admitted</Table.HeaderCell>
            <Table.HeaderCell>Action</Table.HeaderCell>
          </Table.Row>
        </Table.Head>
        <Table.Body>
          {students.map((student) => (
            <Table.Row key={student.id}>
              {selectable ? (
                <Table.Cell>
                  {student.is_graduated ? null : (
                    <input
                      type="checkbox"
                      aria-label={`Select ${student.full_name}`}
                      checked={selectedIds.includes(student.id)}
                      onChange={() => onToggleStudent?.(student.id)}
                      className="size-4 cursor-pointer accent-sky-700"
                    />
                  )}
                </Table.Cell>
              ) : null}
              <Table.Cell variant="primary">
                <div className="flex items-center gap-3">
                  <AvatarComponent fullName={student.full_name} size={40} />
                  <div className="space-y-1">
                    <p className="flex flex-wrap items-center gap-2">
                      {student.full_name}
                      {student.is_graduated ? <StudentStatusBadges isGraduated /> : null}
                    </p>
                    <p className="text-xs font-normal text-slate-500">{student.student_id}</p>
                  </div>
                </div>
              </Table.Cell>
              <Table.Cell>{formatAdmissionDate(student.admission_date)}</Table.Cell>
              <Table.Cell>
                <div className="flex items-center gap-2">
                  <ActionButton
                    icon="hugeicons:view"
                    label={`View ${student.full_name}`}
                    onClick={() => navigate(`/students/${student.id}`)}
                  />
                  {showUnassign ? (
                    <ActionButton
                      icon="hugeicons:user-minus-02"
                      label={`Unassign ${student.full_name}`}
                      onClick={() => onUnassignStudent?.(student)}
                    />
                  ) : null}
                </div>
              </Table.Cell>
            </Table.Row>
          ))}
        </Table.Body>
      </Table>
    </TableWrapper>
  )
}

export default ClassStudentsTable
