import { useState } from 'react'
import toast from 'react-hot-toast'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Button, FormLabel, Modal, SelectField, ToggleField } from '@/components/ui'
import LoadingSpinner from '@/components/ui/LoadingSpinner'
import { getApiErrorMessage } from '@/utils'
import { SCHOOL_SETTINGS_QUERY_KEY, getSchoolSettings } from '@/features/settings/services'
import type {
  DebtReminderFrequency,
  GuardianAudience,
  GuardianChannel,
  ReportParentNotifyMode,
  SchoolSettings,
} from '@/features/settings/types'
import { schoolChannelOptions } from '@/features/settings/channels'
import SettingsSection from '@/features/settings/components/SettingsSection'
import { useSchoolSettingPatch } from '@/features/settings/useSchoolSettingPatch'
import { Link } from 'react-router-dom'
import { getMessageTemplates, previewMessageTemplate, updateMessageTemplate } from '../services'
import type { MessageTemplate, MessageTemplatePreview } from '../types'

const AUDIENCE_OPTIONS = [
  { value: 'primary', label: 'Primary guardian only' },
  { value: 'all', label: 'All linked guardians' },
]

const REPORT_MODE_OPTIONS = [
  { value: 'manual', label: 'Staff triggered (default)' },
  { value: 'auto', label: 'Automatic when report PDF is generated' },
]

const DEBT_FREQUENCY_OPTIONS = [
  { value: 'end_of_month', label: 'End of each month (default)' },
  { value: 'weekly', label: 'Weekly (Mondays)' },
  { value: 'biweekly', label: 'Every 2 weeks (Mondays)' },
]

const EVENT_ROWS: {
  enabledKey: keyof SchoolSettings
  channelsKey: keyof SchoolSettings
  eventType: string
  label: string
  helper: string
}[] = [
  {
    enabledKey: 'guardian_ward_enrolled_enabled',
    channelsKey: 'guardian_ward_enrolled_channels',
    eventType: 'ward_enrolled',
    label: 'Ward enrolled',
    helper: 'When a student is added to the school.',
  },
  {
    enabledKey: 'guardian_payment_receipt_enabled',
    channelsKey: 'guardian_payment_receipt_channels',
    eventType: 'payment_receipt',
    label: 'Payment + receipt link',
    helper: 'When a fee payment is recorded, send a signed receipt link (SMS and/or email).',
  },
  {
    enabledKey: 'guardian_debt_reminder_enabled',
    channelsKey: 'guardian_debt_reminder_channels',
    eventType: 'debt_reminder',
    label: 'Debt reminders',
    helper: 'Manual reminders from the Fees desk, plus optional automatic reminders on a schedule.',
  },
  {
    enabledKey: 'guardian_report_ready_enabled',
    channelsKey: 'guardian_report_ready_channels',
    eventType: 'report_ready',
    label: 'Report ready',
    helper: 'Send guardians a signed link when their ward’s report is ready to download.',
  },
  {
    enabledKey: 'guardian_next_term_fees_enabled',
    channelsKey: 'guardian_next_term_fees_channels',
    eventType: 'next_term_fees',
    label: 'Next-term fees',
    helper:
      'When a fee structure is applied (or a student is billed later), send each guardian their ward’s itemised fee schedule with a signed download link.',
  },
]

function AllowedChannelsField({
  saved,
  smsEnabled,
  emailEnabled,
  disabled,
  onChange,
}: {
  saved: string
  smsEnabled: boolean
  emailEnabled: boolean
  disabled: boolean
  onChange: (value: GuardianChannel) => void
}) {
  const options = schoolChannelOptions(smsEnabled, emailEnabled)
  if (options.length === 0) {
    return (
      <p className="text-sm text-slate-500">
        SMS and email are turned off for the platform, so this event is not sent.
      </p>
    )
  }
  if (options.length === 1) {
    const only = options[0].value === 'sms' ? 'SMS' : 'email'
    const blocked =
      (saved === 'sms' && !smsEnabled) || (saved === 'email' && !emailEnabled)
    return (
      <p className="text-sm text-slate-500">
        {blocked
          ? `${saved === 'sms' ? 'SMS' : 'Email'} is turned off for the platform, so this event is not sent.`
          : `Messages go by ${only}.`}
      </p>
    )
  }
  return (
    <div className="max-w-xs space-y-2">
      <FormLabel label="Allowed channels" className="font-normal text-base" />
      <SelectField
        options={options}
        value={saved}
        onChange={(value) => onChange(value as GuardianChannel)}
        disabled={disabled}
      />
    </div>
  )
}

const TEMPLATES_QUERY_KEY = 'messaging-templates'
const textareaClassName =
  'w-full rounded-lg border border-slate-300 bg-slate-100 px-3 py-3 text-base text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-slate-400 focus:ring-1 focus:ring-slate-400 disabled:cursor-not-allowed disabled:bg-slate-50'

type TemplateDraft = {
  sms_body: string
  sms_body_all_time: string
  email_subject: string
  email_text: string
}

function EventTemplateEditor({
  template,
  smsEnabled,
  emailEnabled,
}: {
  template: MessageTemplate
  smsEnabled: boolean
  emailEnabled: boolean
}) {
  const queryClient = useQueryClient()
  const [open, setOpen] = useState(false)
  const [channelTab, setChannelTab] = useState<'sms' | 'email'>('sms')
  const [allTime, setAllTime] = useState(false)
  const serverDraft: TemplateDraft = {
    sms_body: template.sms_body,
    sms_body_all_time: template.sms_body_all_time,
    email_subject: template.email_subject,
    email_text: template.email_text,
  }
  const serverKey = [
    template.event_type,
    template.updated_at ?? '',
    serverDraft.sms_body,
    serverDraft.sms_body_all_time,
    serverDraft.email_subject,
    serverDraft.email_text,
  ].join('\u0000')
  const [override, setOverride] = useState<{ key: string; draft: TemplateDraft } | null>(null)
  const draft = override?.key === serverKey ? override.draft : serverDraft
  const setDraft = (next: TemplateDraft | ((prev: TemplateDraft) => TemplateDraft)) => {
    setOverride((current) => {
      const prev = current?.key === serverKey ? current.draft : serverDraft
      return { key: serverKey, draft: typeof next === 'function' ? next(prev) : next }
    })
  }
  const [preview, setPreview] = useState<MessageTemplatePreview | null>(null)

  const { mutate: saveTemplate, isPending: saving } = useMutation({
    mutationFn: updateMessageTemplate,
    onSuccess: (rows) => {
      toast.success('Message template saved')
      queryClient.setQueryData([TEMPLATES_QUERY_KEY], rows)
    },
    onError: (error) => {
      toast.error(getApiErrorMessage(error, 'Unable to save template'))
    },
  })

  const { mutate: runPreview, isPending: previewing } = useMutation({
    mutationFn: previewMessageTemplate,
    onSuccess: setPreview,
    onError: (error) => {
      toast.error(getApiErrorMessage(error, 'Unable to preview'))
    },
  })

  const channelTabs = (['sms', 'email'] as const).filter((tab) =>
    tab === 'sms' ? smsEnabled : emailEnabled,
  )
  const activeTab = channelTabs.includes(channelTab) ? channelTab : channelTabs[0]
  const isDebt = template.event_type === 'debt_reminder'
  const smsValue = isDebt && allTime ? draft.sms_body_all_time : draft.sms_body
  const smsIsCustom =
    isDebt && allTime ? template.sms_body_all_time_is_custom : template.sms_body_is_custom

  const closeEditor = () => {
    if (preview) {
      setPreview(null)
      return
    }
    setOpen(false)
  }

  return (
    <div className="border-t border-slate-200 pt-3">
      <button
        type="button"
        className="text-sm font-medium text-sky-700 hover:underline"
        onClick={() => setOpen(true)}
      >
        Edit message template
      </button>

      <Modal
        open={open}
        title={`Edit ${template.label}`}
        onClose={closeEditor}
        scrollable
        className="max-w-xl"
      >
        <div className="space-y-4">
          {channelTabs.length === 0 ? (
            <p className="text-sm text-slate-600">
              SMS and email are turned off for the platform, so this message is not sent.
            </p>
          ) : null}
          {channelTabs.length > 1 ? (
            <div className="flex flex-wrap gap-2">
              {channelTabs.map((tab) => (
                <button
                  key={tab}
                  type="button"
                  onClick={() => {
                    setChannelTab(tab)
                    setPreview(null)
                  }}
                  className={
                    activeTab === tab
                      ? 'rounded-md bg-slate-800 px-3 py-1.5 text-sm text-white'
                      : 'rounded-md bg-slate-100 px-3 py-1.5 text-sm text-slate-700'
                  }
                >
                  {tab === 'sms' ? 'SMS' : 'Email'}
                </button>
              ))}
            </div>
          ) : null}

          {activeTab ? (
            <p className="text-xs text-slate-500">
              Placeholders: {template.placeholders.map((row) => `{{${row.key}}}`).join(', ')}
            </p>
          ) : null}

          {activeTab === 'sms' ? (
            <div className="space-y-3">
              {isDebt ? (
                <ToggleField
                  checked={allTime}
                  onChange={(event) => setAllTime(event.target.checked)}
                >
                  Edit all-time debt reminder SMS
                </ToggleField>
              ) : null}
              <div className="space-y-1.5">
                <FormLabel label="SMS body" className="font-normal text-base" />
                <p className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-600">
                  Fixed prefix: <span className="font-medium">{template.sms_prefix_example}</span>
                </p>
                <textarea
                  rows={4}
                  className={textareaClassName}
                  value={smsValue}
                  onChange={(event) =>
                    setDraft((prev) =>
                      isDebt && allTime
                        ? { ...prev, sms_body_all_time: event.target.value }
                        : { ...prev, sms_body: event.target.value },
                    )
                  }
                />
                <p className="text-xs text-slate-500">
                  {smsIsCustom ? 'Custom copy' : 'Using system default'} · SMS credits = segments
                  after the prefix is applied.
                </p>
              </div>
            </div>
          ) : activeTab === 'email' ? (
            <div className="space-y-3">
              <div className="space-y-1.5">
                <FormLabel label="Email subject" className="font-normal text-base" />
                <input
                  className={textareaClassName}
                  value={draft.email_subject}
                  onChange={(event) =>
                    setDraft((prev) => ({ ...prev, email_subject: event.target.value }))
                  }
                />
              </div>
              <div className="space-y-1.5">
                <FormLabel label="Email body (text)" className="font-normal text-base" />
                <textarea
                  rows={6}
                  className={textareaClassName}
                  value={draft.email_text}
                  onChange={(event) =>
                    setDraft((prev) => ({ ...prev, email_text: event.target.value }))
                  }
                />
                <p className="text-xs text-slate-500">
                  Leave on system default HTML styling unless you save custom text. Saving text
                  replaces the branded HTML email with a plain styled version.
                </p>
              </div>
            </div>
          ) : null}

          {activeTab ? (
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              className="w-auto"
              loading={previewing}
              loadingText="Previewing..."
              onClick={() =>
                runPreview({
                  event_type: template.event_type,
                  channel: activeTab,
                  sms_body: draft.sms_body,
                  sms_body_all_time: draft.sms_body_all_time,
                  email_subject: draft.email_subject,
                  email_text: draft.email_text,
                  all_time: isDebt && allTime,
                })
              }
            >
              Preview
            </Button>
            <Button
              type="button"
              className="w-auto"
              loading={saving}
              loadingText="Saving..."
              onClick={() =>
                saveTemplate({
                  event_type: template.event_type,
                  ...(activeTab === 'sms'
                    ? isDebt && allTime
                      ? { sms_body_all_time: draft.sms_body_all_time }
                      : { sms_body: draft.sms_body }
                    : {
                        email_subject: draft.email_subject,
                        email_text: draft.email_text,
                      }),
                })
              }
            >
              Save template
            </Button>
            <Button
              type="button"
              variant="outline"
              className="w-auto"
              loading={saving}
              loadingText="Restoring..."
              onClick={() =>
                saveTemplate({
                  event_type: template.event_type,
                  restore:
                    activeTab === 'sms'
                      ? isDebt && allTime
                        ? ['sms_body_all_time']
                        : ['sms_body']
                      : ['email_subject', 'email_text', 'email_html'],
                })
              }
            >
              Restore default
            </Button>
          </div>
          ) : null}
        </div>
      </Modal>

      <Modal
        open={preview !== null}
        title={preview?.channel === 'email' ? 'Email preview' : 'SMS preview'}
        onClose={() => setPreview(null)}
        scrollable
        className="max-w-lg"
      >
        {preview ? (
          <div className="space-y-3">
            {preview.channel === 'email' && preview.rendered_subject ? (
              <p className="text-sm text-slate-700">
                <span className="font-medium">Subject:</span> {preview.rendered_subject}
              </p>
            ) : null}
            <pre className="whitespace-pre-wrap break-words rounded-md border border-slate-200 bg-slate-50 p-3 text-sm text-slate-700">
              {preview.rendered}
            </pre>
            {preview.sms ? (
              <dl className="grid grid-cols-2 gap-2 text-sm text-slate-600 sm:grid-cols-4">
                <div>
                  <dt className="text-xs uppercase tracking-wide text-slate-400">Characters</dt>
                  <dd className="font-medium text-slate-800">{preview.sms.characters}</dd>
                </div>
                <div>
                  <dt className="text-xs uppercase tracking-wide text-slate-400">Encoding</dt>
                  <dd className="font-medium text-slate-800">{preview.sms.encoding}</dd>
                </div>
                <div>
                  <dt className="text-xs uppercase tracking-wide text-slate-400">Segments</dt>
                  <dd className="font-medium text-slate-800">{preview.sms.segments}</dd>
                </div>
                <div>
                  <dt className="text-xs uppercase tracking-wide text-slate-400">
                    Credits / recipient
                  </dt>
                  <dd className="font-medium text-slate-800">
                    {preview.sms.credits_per_recipient}
                  </dd>
                </div>
              </dl>
            ) : null}
          </div>
        ) : null}
      </Modal>
    </div>
  )
}

const ParentMessagesSection = () => {
  const { data, isLoading } = useQuery({
    queryKey: [SCHOOL_SETTINGS_QUERY_KEY],
    queryFn: getSchoolSettings,
  })
  const { data: templates = [], isLoading: templatesLoading } = useQuery({
    queryKey: [TEMPLATES_QUERY_KEY],
    queryFn: getMessageTemplates,
  })
  const settings = data ?? null
  const templatesByType = Object.fromEntries(templates.map((row) => [row.event_type, row]))
  const { mutate: saveSetting, isPending } = useSchoolSettingPatch()

  return (
    <SettingsSection
      title="Messages config"
      description="Choose which events notify guardians by SMS or email, and edit the copy sent for each event. Messages only go out on channels the school allows, the parent prefers, and for which a phone number or email is on file."
    >
      {isLoading || templatesLoading || !settings ? (
        <LoadingSpinner className="mx-auto" />
      ) : (
        <div className="space-y-8">
          <div className="max-w-xs space-y-2">
            <FormLabel label="Default audience" className="font-normal text-base" />
            <SelectField
              options={AUDIENCE_OPTIONS}
              value={settings.guardian_audience}
              disabled={isPending}
              onChange={(value) => saveSetting({ guardian_audience: value as GuardianAudience })}
            />
            <p className="text-sm text-slate-500">
              Who receives parent messages by default — primary guardian only, or every linked
              guardian.
            </p>
          </div>

          <div className="space-y-4">
            <h3 className="text-sm font-medium text-slate-800">Events</h3>
            {EVENT_ROWS.map((row) => {
              const template = templatesByType[row.eventType]
              return (
                <div
                  key={row.enabledKey}
                  className="rounded-md border border-slate-200 bg-slate-50/60 p-4 space-y-3"
                >
                  <ToggleField
                    checked={Boolean(settings[row.enabledKey])}
                    disabled={isPending}
                    onChange={(event) =>
                      saveSetting({
                        [row.enabledKey]: event.target.checked,
                      } as Partial<SchoolSettings>)
                    }
                  >
                    {row.label}
                  </ToggleField>
                  <p className="text-sm text-slate-500">{row.helper}</p>
                  <AllowedChannelsField
                    saved={String(settings[row.channelsKey])}
                    smsEnabled={Boolean(settings.sms_enabled)}
                    emailEnabled={Boolean(settings.email_enabled)}
                    disabled={isPending || !settings[row.enabledKey]}
                    onChange={(value) =>
                      saveSetting({
                        [row.channelsKey]: value,
                      } as Partial<SchoolSettings>)
                    }
                  />

                  {row.enabledKey === 'guardian_debt_reminder_enabled' ? (
                    <div className="space-y-3 border-t border-slate-200 pt-3">
                      <ToggleField
                        checked={Boolean(settings.guardian_debt_reminder_auto_enabled)}
                        disabled={isPending || !settings.guardian_debt_reminder_enabled}
                        onChange={(event) =>
                          saveSetting({
                            guardian_debt_reminder_auto_enabled: event.target.checked,
                          })
                        }
                      >
                        Send automatically on a schedule
                      </ToggleField>
                      <p className="text-sm text-slate-500">
                        Default is end of each month. Automatic reminders run around 8:00 AM Accra
                        time.
                      </p>
                      <div className="max-w-xs space-y-2">
                        <FormLabel label="Automatic frequency" className="font-normal text-base" />
                        <SelectField
                          options={DEBT_FREQUENCY_OPTIONS}
                          value={settings.guardian_debt_reminder_frequency}
                          onChange={(value) =>
                            saveSetting({
                              guardian_debt_reminder_frequency: value as DebtReminderFrequency,
                            })
                          }
                          disabled={
                            isPending ||
                            !settings.guardian_debt_reminder_enabled ||
                            !settings.guardian_debt_reminder_auto_enabled
                          }
                        />
                      </div>
                    </div>
                  ) : null}

                  {row.enabledKey === 'guardian_report_ready_enabled' ? (
                    <div className="space-y-3 border-t border-slate-200 pt-3">
                      <FormLabel label="When to send" className="font-normal text-base" />
                      <p className="text-sm text-slate-500">
                        Staff can send from Assessment details, or messages go out automatically
                        when the report PDF is generated.
                      </p>
                      <div className="max-w-md space-y-2">
                        <SelectField
                          options={REPORT_MODE_OPTIONS}
                          value={settings.report_parent_notify_mode}
                          onChange={(value) =>
                            saveSetting({
                              report_parent_notify_mode: value as ReportParentNotifyMode,
                            })
                          }
                          disabled={isPending || !settings.guardian_report_ready_enabled}
                        />
                      </div>
                    </div>
                  ) : null}

                  {template ? (
                    <EventTemplateEditor
                      template={template}
                      smsEnabled={Boolean(settings.sms_enabled)}
                      emailEnabled={Boolean(settings.email_enabled)}
                    />
                  ) : null}
                </div>
              )
            })}
          </div>

          <div className="rounded-md border border-dashed border-slate-300 bg-white p-4">
            <h3 className="text-sm font-medium text-slate-800">Messaging credits</h3>
            <p className="mt-1 text-sm text-slate-500">
              Balances and SMS/email add-ons live on the Billing page. Delivery attempts are logged
              under Messaging → History.
            </p>
            <Link
              to="/settings/billing"
              className="mt-3 inline-block text-sm font-medium text-sky-700 hover:underline"
            >
              Open Billing →
            </Link>
          </div>
        </div>
      )}
    </SettingsSection>
  )
}

export default ParentMessagesSection
