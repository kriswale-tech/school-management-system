export type ClassEntry = {
  id: string
  class_level_id: string
  display_name: string
  student_count: number
  is_default: boolean
}

export type AllClassesLevel = {
  id: string
  name: string
  order: number
  classes: ClassEntry[]
}

export type AllClassesResponse = {
  term_id: string
  levels: AllClassesLevel[]
}

export type AllClassesQueryParams = {
  term?: string
}

export type ClassTeacherSummary = {
  id: string
  full_name: string
}

export type ClassListItem = {
  id: string
  name: string
  level_id: string
  level_name: string
  class_level_id: string
  class_level_name: string
  students_count: number
  subjects_count: number
  unassigned_subjects_count: number
  class_teacher: ClassTeacherSummary | null
  is_default: boolean
  is_assigned: boolean
  needs_attention: boolean
  capacity: number | null
}

export type ClassListResponse = {
  term_id: string
  results: ClassListItem[]
}

export type ClassListQueryParams = {
  term?: string
  search?: string
}

export type ClassStats = {
  term_id: string
  total_classes: number
  total_students: number
  total_teachers_assigned: number
  unassigned_classes: number
  assigned_classes: number
  unassigned_class_subjects: number
  total_class_subjects: number
  assigned_class_subjects: number
  empty_classes: number
  classes_with_students: number
}

export type ClassDetail = {
  id: string
  name: string
  level_id: string
  level_name: string
  class_level_id: string
  class_level_name: string
  students_count: number
  subjects_count: number
  unassigned_subjects_count: number
  class_teacher: ClassTeacherSummary | null
  class_teacher_assignment_id: string | null
  is_default: boolean
  is_assigned: boolean
  needs_attention: boolean
  capacity: number | null
  term_id: string
}

export type ClassGraduation = {
  enabled: boolean
  class_name: string
  term_name: string
}

export type ClassStudent = {
  id: string
  full_name: string
  student_id: string
  admission_date: string
  is_graduated?: boolean
  report_released?: boolean
}

export type ClassStudentListResponse = {
  term_id: string
  graduation?: ClassGraduation | null
  results: ClassStudent[]
}

export type GraduateClassResult = {
  graduated_count: number
  missing_report_count: number
  class_name: string
}

export type ClassSubjectKind = 'class_subject' | 'subject_group'

export type ClassSubjectRow = {
  id: string
  kind: ClassSubjectKind
  class_subject_id: string
  subject_group_id: string | null
  name: string
  subject_name: string
  group_name: string | null
  students_count: number
  teacher: ClassTeacherSummary | null
  teaching_assignment_id: string | null
}

export type ClassSubjectListResponse = {
  term_id: string
  results: ClassSubjectRow[]
}

export type SubjectClassPairing = {
  id: string
  stream_id: string
  class_name: string
  kind: ClassSubjectKind
  class_subject_id: string
  subject_group_id: string | null
  subject_name: string
  group_name: string | null
  name: string
  students_count: number
  teacher: ClassTeacherSummary | null
  teaching_assignment_id: string | null
  needs_attention: boolean
}

export type SubjectClassListResponse = {
  term_id: string
  results: SubjectClassPairing[]
}

export type SubjectClassListQueryParams = {
  term?: string
  search?: string
}

export type ClassTeacherOption = {
  id: string
  full_name: string
  class_teacher_summary: string
  teaching_summary: string
}

export type ClassTeacherOptionListResponse = {
  term_id: string
  results: ClassTeacherOption[]
}

export type AssignClassTeacherPayload = {
  teacher_id: string
}

export type AssignSubjectTeacherPayload = {
  teacher_id: string
  class_subject_id: string
  subject_group_id?: string | null
}

export type LevelAssignableSubject = {
  subject_id: string
  name: string
  classes_count: number
  assigned_classes_count: number
}

export type LevelAssignableSubjectList = {
  level_id: string
  level_name: string
  results: LevelAssignableSubject[]
}

export type AssignLevelSubjectTeacherPayload = {
  teacher_id: string
  subject_id: string
}

export type LevelSubjectTeacherAssignResult = {
  term_id: string
  level_id: string
  level_name: string
  subject_id: string
  subject_name: string
  assigned_count: number
  replaced_count: number
  skipped_grouped_classes: string[]
}

export type TeachingAssignmentDetail = {
  id: string
  class_subject_id: string
  class_level_id: string
  class_level_name: string
  subject_id: string
  subject_name: string
  subject_label: string
  stream_id: string | null
  stream_name: string | null
  subject_group_id: string | null
  subject_group_name: string | null
  display_class_name: string
  students_count: number
  unassigned_students_count: number
  is_grouped: boolean
  view_stream_id: string | null
  term_id: string
}

export type SubjectGroupCandidateStatus = 'unassigned' | 'this_group' | 'other_group'

export type SubjectGroupCandidate = {
  id: string
  full_name: string
  student_id: string
  status: SubjectGroupCandidateStatus
  current_group_id: string | null
  current_group_name: string | null
  selectable: boolean
}

export type SubjectGroupCandidateList = {
  term_id: string
  subject_group_id: string
  subject_group_name: string
  unassigned_students_count: number
  results: SubjectGroupCandidate[]
}
