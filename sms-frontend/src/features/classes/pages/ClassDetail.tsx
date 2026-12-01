import ActionBar from '@/components/shared/ActionBar'
import TabComponent from '@/components/shared/TabComponent'
import { Button, DotComponent, Modal } from '@/components/ui'
import { Capability } from '@/features/auth/capabilities'
import { useCan } from '@/features/auth/hooks'
import { useAuthStore } from '@/features/auth/store'
import ClassPerformancePanel from '@/features/reports/components/ClassPerformancePanel'
import { getApiErrorMessage } from '@/utils'
import { Icon } from '@iconify/react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { useState } from 'react'
import { useParams, useSearchParams } from 'react-router-dom'
import AssignClassTeacher from '../components/AssignClassTeacher'
import ClassStudentsTable from '../components/ClassStudentsTable'
import ClassSubjectsTable from '../components/ClassSubjectsTable'
import {
  getClassDetail,
  getClassPerformance,
  getClassStudents,
  getClassSubjects,
  graduateClassStudents,
} from '../services'

const TAB_STUDENTS = 'Students'
const TAB_SUBJECTS = 'Subjects'
const TAB_PERFORMANCE = 'Performance'

const TAB_FROM_QUERY: Record<string, string> = {
  students: TAB_STUDENTS,
  subjects: TAB_SUBJECTS,
  performance: TAB_PERFORMANCE,
}

const QUERY_FROM_TAB: Record<string, string> = {
  [TAB_STUDENTS]: 'students',
  [TAB_SUBJECTS]: 'subjects',
  [TAB_PERFORMANCE]: 'performance',
}

const ClassDetail = () => {
  const { id: streamId } = useParams<{ id: string }>()
  const [searchParams, setSearchParams] = useSearchParams()
  const queryClient = useQueryClient()
  const canManageClasses = useCan(Capability.CLASSES_MANAGE)
  const isAdmin = useAuthStore((state) => state.user?.role === 'admin')
  const [selectedStudentIds, setSelectedStudentIds] = useState<string[]>([])
  const [graduateOpen, setGraduateOpen] = useState(false)
  const tabParam = searchParams.get('tab')
  const activeTab =
    (tabParam && TAB_FROM_QUERY[tabParam.toLowerCase()]) || TAB_STUDENTS
  const [assignClassTeacherOpen, setAssignClassTeacherOpen] = useState(false)

  const selectTab = (label: string) => {
    const key = QUERY_FROM_TAB[label]
    if (!key) return
    const next = new URLSearchParams(searchParams)
    if (key === 'students') next.delete('tab')
    else next.set('tab', key)
    setSearchParams(next, { replace: true })
  }

  const {
    data: classDetail,
    isLoading: isLoadingDetail,
    isError,
    error,
  } = useQuery({
    queryKey: ['classes', 'detail', streamId],
    queryFn: () => getClassDetail(streamId!),
    enabled: Boolean(streamId),
  })

  const { data: studentsData, isLoading: isLoadingStudents } = useQuery({
    queryKey: ['classes', 'students', streamId],
    queryFn: () => getClassStudents(streamId!),
    enabled: Boolean(streamId) && activeTab === TAB_STUDENTS,
  })
  const students = studentsData?.results ?? []
  const canGraduate = Boolean(isAdmin && studentsData?.graduation?.enabled)
  const selectedStudents = students.filter((student) => selectedStudentIds.includes(student.id))
  const missingReportCount = selectedStudents.filter((student) => !student.report_released).length

  const { mutate: graduateSelected, isPending: isGraduating } = useMutation({
    mutationFn: () => graduateClassStudents(streamId!, selectedStudentIds),
    onSuccess: (result) => {
      setGraduateOpen(false)
      setSelectedStudentIds([])
      void queryClient.invalidateQueries({ queryKey: ['classes', 'students', streamId] })
      void queryClient.invalidateQueries({ queryKey: ['students'] })
      void queryClient.invalidateQueries({ queryKey: ['assessments'] })
      const noun = result.graduated_count === 1 ? 'pupil' : 'pupils'
      toast.success(`${result.graduated_count} ${noun} graduated`)
    },
    onError: (graduateError) => {
      toast.error(getApiErrorMessage(graduateError, 'Unable to graduate these pupils'))
    },
  })

  const toggleStudent = (studentId: string) => {
    setSelectedStudentIds((current) => (
      current.includes(studentId)
        ? current.filter((id) => id !== studentId)
        : [...current, studentId]
    ))
  }

  const toggleAllStudents = () => {
    const openIds = students.filter((student) => !student.is_graduated).map((student) => student.id)
    const allSelected = openIds.length > 0 && openIds.every((id) => selectedStudentIds.includes(id))
    setSelectedStudentIds(allSelected ? [] : openIds)
  }

  const { data: subjectsData, isLoading: isLoadingSubjects } = useQuery({
    queryKey: ['classes', 'subjects', streamId],
    queryFn: () => getClassSubjects(streamId!),
    enabled: Boolean(streamId) && activeTab === TAB_SUBJECTS,
  })

  const {
    data: performance,
    isLoading: isLoadingPerformance,
    isError: isPerformanceError,
    error: performanceError,
  } = useQuery({
    queryKey: ['classes', 'performance', streamId],
    queryFn: () => getClassPerformance(streamId!),
    enabled: Boolean(streamId) && activeTab === TAB_PERFORMANCE,
  })

  const tabs = [
    {
      label: TAB_STUDENTS,
      onClick: () => selectTab(TAB_STUDENTS),
    },
    {
      label: TAB_SUBJECTS,
      onClick: () => selectTab(TAB_SUBJECTS),
      attention: Boolean(classDetail?.needs_attention),
    },
    {
      label: TAB_PERFORMANCE,
      onClick: () => selectTab(TAB_PERFORMANCE),
    },
  ]

  const invalidateClassQueries = () => {
    void queryClient.invalidateQueries({ queryKey: ['classes', 'detail', streamId] })
    void queryClient.invalidateQueries({ queryKey: ['classes', 'subjects', streamId] })
    void queryClient.invalidateQueries({ queryKey: ['classes', 'list'] })
    void queryClient.invalidateQueries({ queryKey: ['classes', 'stats'] })
    void queryClient.invalidateQueries({ queryKey: ['classes', 'teachers'] })
  }

  return (
    <div className="space-y-6">
      <ActionBar title="Class Detail" back={true} />

      <div className="bg-white p-4 custom-shadow-md">
        {isLoadingDetail ? (
          <p className="text-sm text-slate-500 py-8">Loading class details…</p>
        ) : isError || !classDetail ? (
          <p className="text-sm text-red-600 py-8" role="alert">
            {getApiErrorMessage(error, 'Unable to load class details.')}
          </p>
        ) : (
          <>
            <h2 className="text-2xl font-medium mb-1">{classDetail.name}</h2>

            <div className="flex flex-wrap items-center gap-x-0">
              <span className="text-sm text-gray-500">{classDetail.level_name}</span>
              <DotComponent />
              <span className="text-sm text-gray-500">
                {classDetail.students_count}{' '}
                {classDetail.students_count === 1 ? 'student' : 'students'}
              </span>
              <DotComponent />
              {classDetail.class_teacher ? (
                canManageClasses ? (
                  <button
                    type="button"
                    className="inline-flex items-center gap-1 text-sm text-gray-500 hover:text-slate-700 cursor-pointer"
                    onClick={() => setAssignClassTeacherOpen(true)}
                  >
                    {classDetail.class_teacher.full_name} (Class Teacher)
                    <Icon icon="hugeicons:pencil-edit-02" className="size-4" />
                  </button>
                ) : (
                  <span className="text-sm text-gray-500">
                    {classDetail.class_teacher.full_name} (Class Teacher)
                  </span>
                )
              ) : canManageClasses ? (
                <button
                  type="button"
                  className="text-sm text-red-600 cursor-pointer"
                  onClick={() => setAssignClassTeacherOpen(true)}
                >
                  Assign Class Teacher
                </button>
              ) : (
                <span className="text-sm text-slate-500">No class teacher assigned</span>
              )}
            </div>

            <div className="mt-10">
              <TabComponent tabs={tabs} activeTab={activeTab} />
            </div>

            <div className="mt-10">
              {activeTab === TAB_STUDENTS && (
                <div className="space-y-4">
                  {canGraduate && studentsData?.graduation ? (
                    <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-slate-50 px-4 py-3">
                      <p className="text-sm text-slate-600">
                        This is the last term for{' '}
                        <span className="font-medium text-slate-900">
                          {studentsData.graduation.class_name}
                        </span>
                        . Graduated pupils stay on this list. Fee reminders still go out if they owe,
                        and they drop off report warnings.
                      </p>
                      <Button
                        type="button"
                        className="w-auto px-4"
                        disabled={selectedStudentIds.length === 0}
                        onClick={() => setGraduateOpen(true)}
                      >
                        Graduate
                      </Button>
                    </div>
                  ) : null}
                  <ClassStudentsTable
                    students={students}
                    isLoading={isLoadingStudents}
                    selectable={canGraduate}
                    selectedIds={selectedStudentIds}
                    onToggleStudent={toggleStudent}
                    onToggleAll={toggleAllStudents}
                  />
                </div>
              )}
              {activeTab === TAB_SUBJECTS && streamId && (
                <ClassSubjectsTable
                  streamId={streamId}
                  subjects={subjectsData?.results ?? []}
                  isLoading={isLoadingSubjects}
                  onAssigned={invalidateClassQueries}
                />
              )}
              {activeTab === TAB_PERFORMANCE && (
                <>
                  {isLoadingPerformance ? (
                    <p className="text-sm text-slate-500 py-8">Loading performance…</p>
                  ) : isPerformanceError || !performance ? (
                    <p className="text-sm text-red-600 py-8" role="alert">
                      {getApiErrorMessage(
                        performanceError,
                        'Unable to load class performance.',
                      )}
                    </p>
                  ) : (
                    <ClassPerformancePanel data={performance} />
                  )}
                </>
              )}
            </div>
          </>
        )}
      </div>

      {canManageClasses && streamId && classDetail ? (
        <AssignClassTeacher
          open={assignClassTeacherOpen}
          streamId={streamId}
          classDisplayName={classDetail.name}
          selectedTeacherId={classDetail.class_teacher?.id ?? null}
          onClose={() => setAssignClassTeacherOpen(false)}
          onAssigned={invalidateClassQueries}
        />
      ) : null}

      <Modal
        open={graduateOpen}
        title="Graduate pupils"
        onClose={() => {
          if (!isGraduating) setGraduateOpen(false)
        }}
        className="max-w-lg"
      >
        <div className="space-y-4">
          <p className="text-sm text-slate-600">
            {selectedStudentIds.length === 1
              ? '1 pupil will be marked graduated.'
              : `${selectedStudentIds.length} pupils will be marked graduated.`}
            {' '}They stay enrolled this term, so anyone who owes is still reminded.
            They will not be enrolled when the next term opens.
          </p>
          {missingReportCount > 0 ? (
            <p className="text-sm text-amber-800">
              {missingReportCount === 1
                ? '1 of these pupils has no released report this term.'
                : `${missingReportCount} of these pupils have no released report this term.`}
            </p>
          ) : null}
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              className="w-auto px-4"
              disabled={isGraduating}
              onClick={() => setGraduateOpen(false)}
            >
              Cancel
            </Button>
            <Button
              type="button"
              className="w-auto px-4"
              loading={isGraduating}
              onClick={() => graduateSelected()}
            >
              Graduate
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  )
}

export default ClassDetail
