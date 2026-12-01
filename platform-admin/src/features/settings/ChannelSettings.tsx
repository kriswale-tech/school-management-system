import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { isAxiosError } from 'axios'
import api from '@/lib/api'
import type { PlatformSettings, SchoolChannelPolicy } from '@/features/auth/types'
import { listSchools } from '@/features/schools/services'

function errorMessage(error: unknown) {
  if (isAxiosError(error)) {
    const data = error.response?.data as { detail?: string } | undefined
    return data?.detail || 'Request failed'
  }
  return 'Request failed'
}

type ChannelKey =
  | 'login_sms_enabled'
  | 'login_email_enabled'
  | 'staff_notify_sms_enabled'
  | 'staff_notify_email_enabled'

const GROUPS: {
  title: string
  body: string
  rows: { key: ChannelKey; label: string; env: 'sms' | 'email' }[]
}[] = [
  {
    title: 'Login codes',
    body: 'The code sent when someone signs in. A person in more than one school receives a channel if any of their schools allows it.',
    rows: [
      { key: 'login_email_enabled', label: 'Email', env: 'email' },
      { key: 'login_sms_enabled', label: 'SMS', env: 'sms' },
    ],
  },
  {
    title: 'Staff notifications',
    body: 'The notice still appears in the app. These switches control the email and the text that can go with it.',
    rows: [
      { key: 'staff_notify_email_enabled', label: 'Email', env: 'email' },
      { key: 'staff_notify_sms_enabled', label: 'SMS', env: 'sms' },
    ],
  },
]

function envOn(settings: { sms_enabled: boolean; email_enabled: boolean }, env: 'sms' | 'email') {
  return env === 'sms' ? settings.sms_enabled : settings.email_enabled
}

function StatusPill({ on, label }: { on: boolean; label: string }) {
  return (
    <span
      className={
        on
          ? 'inline-flex items-center gap-2 rounded-full bg-emerald-50 px-3 py-1 text-sm text-emerald-800'
          : 'inline-flex items-center gap-2 rounded-full bg-slate-100 px-3 py-1 text-sm text-slate-600'
      }
    >
      <span className={on ? 'size-2 rounded-full bg-emerald-500' : 'size-2 rounded-full bg-slate-400'} />
      {label} {on ? 'on' : 'off'}
    </span>
  )
}

function SwitchRow({
  label,
  checked,
  disabled,
  hint,
  onChange,
}: {
  label: string
  checked: boolean
  disabled: boolean
  hint: string
  onChange: (checked: boolean) => void
}) {
  return (
    <label className="flex items-center justify-between gap-4 rounded-xl border border-[var(--color-line)] bg-[var(--color-panel)] px-3 py-2.5 text-sm">
      <span>
        <span className="block font-medium">{label}</span>
        <span className="text-[var(--color-ink)]/60">{hint}</span>
      </span>
      <input
        type="checkbox"
        className="size-4 accent-[var(--color-accent)]"
        checked={checked}
        disabled={disabled}
        onChange={(event) => onChange(event.target.checked)}
      />
    </label>
  )
}

async function patchSchoolChannels(schoolId: string, payload: Partial<SchoolChannelPolicy>) {
  const { data } = await api.patch<SchoolChannelPolicy>(
    `/platform/schools/${schoolId}/channels/`,
    payload,
  )
  return data
}

export default function ChannelSettings({
  settings,
  onPatch,
  pending,
}: {
  settings: PlatformSettings
  onPatch: (payload: Partial<PlatformSettings>) => void
  pending: boolean
}) {
  const queryClient = useQueryClient()
  const [search, setSearch] = useState('')
  const [query, setQuery] = useState('')
  const [schoolId, setSchoolId] = useState<string | null>(null)

  useEffect(() => {
    const timer = window.setTimeout(() => setQuery(search.trim()), 300)
    return () => window.clearTimeout(timer)
  }, [search])

  const schoolsQuery = useQuery({
    queryKey: ['platform-schools', query],
    queryFn: () => listSchools({ search: query, page: 1 }),
    enabled: query.length > 0,
  })

  const policyQuery = useQuery({
    queryKey: ['school-channels', schoolId],
    queryFn: async () => {
      const { data } = await api.get<SchoolChannelPolicy>(`/platform/schools/${schoolId}/channels/`)
      return data
    },
    enabled: Boolean(schoolId),
  })

  const schoolMutation = useMutation({
    mutationFn: (payload: Partial<SchoolChannelPolicy>) => patchSchoolChannels(schoolId!, payload),
    onSuccess: (saved) => {
      toast.success('School channels saved')
      queryClient.setQueryData(['school-channels', schoolId], saved)
    },
    onError: (error) => toast.error(errorMessage(error)),
  })

  const policy = policyQuery.data

  return (
    <div className="space-y-4">
      <section className="rounded-2xl border border-[var(--color-line)] bg-white/90 p-5">
        <h2 className="font-[family-name:var(--font-display)] text-xl font-semibold">
          Channels available
        </h2>
        <p className="mt-1 text-sm text-[var(--color-ink)]/70">
          These come from the server environment. A channel that is off here cannot be turned on
          for any school.
        </p>
        <div className="mt-4 flex flex-wrap gap-2">
          <StatusPill on={settings.email_enabled} label="Email" />
          <StatusPill on={settings.sms_enabled} label="SMS" />
        </div>
      </section>

      <section className="rounded-2xl border border-[var(--color-line)] bg-white/90 p-5">
        <h2 className="font-[family-name:var(--font-display)] text-xl font-semibold">All schools</h2>
        <p className="mt-1 text-sm text-[var(--color-ink)]/70">
          The default for every school that does not have its own setting.
        </p>
        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          {GROUPS.map((group) => (
            <div key={group.title} className="space-y-3">
              <div>
                <h3 className="text-sm font-medium">{group.title}</h3>
                <p className="mt-1 text-sm text-[var(--color-ink)]/60">{group.body}</p>
              </div>
              {group.rows.map((row) => {
                const available = envOn(settings, row.env)
                return (
                  <SwitchRow
                    key={row.key}
                    label={row.label}
                    checked={available && settings[row.key]}
                    disabled={pending || !available}
                    hint={available ? 'All schools' : 'Off in the environment'}
                    onChange={(checked) => onPatch({ [row.key]: checked })}
                  />
                )
              })}
            </div>
          ))}
        </div>
      </section>

      <section className="rounded-2xl border border-[var(--color-line)] bg-white/90 p-5">
        <h2 className="font-[family-name:var(--font-display)] text-xl font-semibold">One school</h2>
        <p className="mt-1 text-sm text-[var(--color-ink)]/70">
          Override the all-schools default for a single school. Clearing a switch puts that
          channel back on the default.
        </p>
        <label className="mt-4 block text-sm">
          <span className="mb-1 block font-medium">Find a school</span>
          <input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="School name"
            className="w-full max-w-md rounded-xl border border-[var(--color-line)] bg-[var(--color-panel)] px-3 py-2"
          />
        </label>
        {query && schoolsQuery.data ? (
          <ul className="mt-3 max-w-md divide-y divide-[var(--color-line)] overflow-hidden rounded-xl border border-[var(--color-line)]">
            {schoolsQuery.data.results.length === 0 ? (
              <li className="px-3 py-2 text-sm text-[var(--color-ink)]/60">No schools found.</li>
            ) : (
              schoolsQuery.data.results.map((school) => (
                <li key={school.id}>
                  <button
                    type="button"
                    className={
                      school.id === schoolId
                        ? 'w-full bg-[var(--color-accent-soft)] px-3 py-2 text-left text-sm'
                        : 'w-full px-3 py-2 text-left text-sm hover:bg-white'
                    }
                    onClick={() => setSchoolId(school.id)}
                  >
                    {school.name}
                  </button>
                </li>
              ))
            )}
          </ul>
        ) : null}

        {policy ? (
          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            {GROUPS.map((group) => (
              <div key={group.title} className="space-y-3">
                <h3 className="text-sm font-medium">
                  {group.title}
                  <span className="ml-2 font-normal text-[var(--color-ink)]/60">
                    {policy.school_name}
                  </span>
                </h3>
                {group.rows.map((row) => {
                  const available = envOn(policy, row.env)
                  const stored = policy[row.key]
                  const effective =
                    group.title === 'Login codes'
                      ? policy.effective_login_channels.includes(row.env)
                      : policy.effective_staff_channels.includes(row.env)
                  return (
                    <div key={row.key} className="space-y-1">
                      <SwitchRow
                        label={row.label}
                        checked={available && effective}
                        disabled={schoolMutation.isPending || !available}
                        hint={
                          !available
                            ? 'Off in the environment'
                            : stored === null
                              ? 'Same as all schools'
                              : 'Custom for this school'
                        }
                        onChange={(checked) => schoolMutation.mutate({ [row.key]: checked })}
                      />
                      {stored !== null && available ? (
                        <button
                          type="button"
                          className="text-sm text-[var(--color-accent)] hover:underline"
                          onClick={() => schoolMutation.mutate({ [row.key]: null })}
                        >
                          Use all-schools setting
                        </button>
                      ) : null}
                    </div>
                  )
                })}
              </div>
            ))}
          </div>
        ) : null}
      </section>
    </div>
  )
}
