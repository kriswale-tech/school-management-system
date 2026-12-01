import { useState } from 'react'
import toast from 'react-hot-toast'
import { useQuery } from '@tanstack/react-query'
import { FormLabel, InputField, ToggleField } from '@/components/ui'
import LoadingSpinner from '@/components/ui/LoadingSpinner'
import { SCHOOL_SETTINGS_QUERY_KEY, getSchoolSettings } from '../services'
import { useSchoolSettingPatch } from '../useSchoolSettingPatch'
import type { SchoolSettings } from '../types'
import SettingsSection from './SettingsSection'

const AlertsSection = () => {
  const { data, isLoading } = useQuery({
    queryKey: [SCHOOL_SETTINGS_QUERY_KEY],
    queryFn: getSchoolSettings,
  })
  const { mutate: save, isPending } = useSchoolSettingPatch({ refreshAlerts: true })
  const [thresholdDraft, setThresholdDraft] = useState<string | null>(null)
  const threshold = thresholdDraft ?? data?.fees_alert_threshold ?? ''

  const saveToggle = (
    key: {
      [K in keyof SchoolSettings]: SchoolSettings[K] extends boolean ? K : never
    }[keyof SchoolSettings],
    checked: boolean,
  ) => {
    save({ [key]: checked })
  }

  const commitThreshold = () => {
    if (!data || isPending) return
    const next = threshold.trim()
    if (!next || next === data.fees_alert_threshold) {
      setThresholdDraft(null)
      return
    }
    const amount = Number(next)
    if (!Number.isFinite(amount) || amount < 0) {
      setThresholdDraft(null)
      toast.error('Fee threshold must be zero or greater.')
      return
    }
    save({ fees_alert_threshold: next }, { onSettled: () => setThresholdDraft(null) })
  }

  return (
    <SettingsSection
      title="Alerts"
      description="These reminders stay inside the system for this term. They show on the notification bell for the people named under each one."
    >
      {isLoading || !data ? (
        <LoadingSpinner className="mx-auto" />
      ) : (
        <div className="divide-y divide-slate-200 border-y border-slate-200">
          <div className="space-y-4 py-5">
            <ToggleField
              checked={data.fees_alert_enabled}
              disabled={isPending}
              description="The school admin and the accountant see this when a student still owes at least the amount you set below for this term."
              onChange={(event) => saveToggle('fees_alert_enabled', event.target.checked)}
            >
              Outstanding fees
            </ToggleField>
            <div className="max-w-xs space-y-2 pl-14">
              <FormLabel label="Fee threshold" className="font-normal text-base" />
              <p className="text-sm leading-5 text-slate-500">
                Show the alert when a student owes at least this amount. Saved when you leave the
                field.
              </p>
              <InputField
                type="number"
                min="0"
                step="0.01"
                value={threshold}
                disabled={isPending}
                onChange={(event) => setThresholdDraft(event.target.value)}
                onBlur={commitThreshold}
                onKeyDown={(event) => {
                  if (event.key !== 'Enter') return
                  event.preventDefault()
                  event.currentTarget.blur()
                }}
              />
            </div>
          </div>
          <div className="py-5">
            <ToggleField
              checked={data.results_alert_enabled}
              disabled={isPending}
              description="The school admin and class teachers see this when a student's report for this term has not been released yet."
              onChange={(event) => saveToggle('results_alert_enabled', event.target.checked)}
            >
              Results not yet released
            </ToggleField>
          </div>
          <div className="py-5">
            <ToggleField
              checked={data.enrollments_alert_enabled}
              disabled={isPending}
              description="The school admin and office staff see this when new students have been enrolled this term."
              onChange={(event) => saveToggle('enrollments_alert_enabled', event.target.checked)}
            >
              New students this term
            </ToggleField>
          </div>
          <div className="py-5">
            <ToggleField
              checked={data.guardians_alert_enabled}
              disabled={isPending}
              description="The school admin and office staff see this when a student has no parent or guardian on their record."
              onChange={(event) => saveToggle('guardians_alert_enabled', event.target.checked)}
            >
              Students with no guardian
            </ToggleField>
          </div>
          <div className="py-5">
            <ToggleField
              checked={data.transition_popup_enabled}
              disabled={isPending}
              description="A message pops up on the school admin's dashboard while there are still steps left before the next term can open."
              onChange={(event) => saveToggle('transition_popup_enabled', event.target.checked)}
            >
              Reminder to open the next term
            </ToggleField>
          </div>
          <div className="py-5">
            <ToggleField
              checked={data.curriculum_alert_enabled}
              disabled={isPending}
              description="The school admin sees this on the bell and on the dashboard until the school accepts the new curriculum for the next term. This term's classes stay as they are."
              onChange={(event) => saveToggle('curriculum_alert_enabled', event.target.checked)}
            >
              New curriculum ready
            </ToggleField>
          </div>
        </div>
      )}
    </SettingsSection>
  )
}

export default AlertsSection
