import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { isAxiosError } from 'axios'
import api from '@/lib/api'
import type { PlatformSettings } from '@/features/auth/types'
import { fetchSettings } from '@/features/auth/services'
import ChannelSettings from './ChannelSettings'

function errorMessage(error: unknown) {
  if (isAxiosError(error)) {
    const data = error.response?.data as { detail?: string } | undefined
    return data?.detail || 'Request failed'
  }
  return 'Request failed'
}

const LINK_FIELDS: {
  key: 'receipt_link_days' | 'report_link_days' | 'fee_schedule_link_days'
  label: string
  hint: string
}[] = [
  {
    key: 'receipt_link_days',
    label: 'Receipt links',
    hint: 'How long a parent can open a payment receipt from the message.',
  },
  {
    key: 'report_link_days',
    label: 'Report links',
    hint: 'How long a parent can open a report from the message.',
  },
  {
    key: 'fee_schedule_link_days',
    label: 'Fee schedule links',
    hint: 'How long a parent can open the next-term fee list from the message.',
  },
]

function DayField({
  label,
  hint,
  value,
  disabled,
  onSave,
}: {
  label: string
  hint: string
  value: number
  disabled: boolean
  onSave: (days: number) => void
}) {
  const [draft, setDraft] = useState(String(value))

  useEffect(() => {
    setDraft(String(value))
  }, [value])

  return (
    <label className="block text-sm">
      <span className="block font-medium">{label}</span>
      <span className="mt-0.5 block text-[var(--color-ink)]/60">{hint}</span>
      <span className="mt-2 flex items-center gap-2">
        <input
          type="number"
          min={1}
          max={365}
          value={draft}
          disabled={disabled}
          onChange={(event) => setDraft(event.target.value)}
          onBlur={() => {
            const next = Number(draft)
            if (!Number.isInteger(next) || next < 1 || next > 365) {
              setDraft(String(value))
              return
            }
            if (next !== value) onSave(next)
          }}
          className="w-24 rounded-xl border border-[var(--color-line)] bg-[var(--color-panel)] px-3 py-2"
        />
        <span className="text-[var(--color-ink)]/60">days</span>
      </span>
    </label>
  )
}

function ParentLinkSettings({
  settings,
  pending,
  onPatch,
}: {
  settings: PlatformSettings
  pending: boolean
  onPatch: (payload: Partial<PlatformSettings>) => void
}) {
  return (
    <section className="rounded-2xl border border-[var(--color-line)] bg-white/90 p-5">
      <h2 className="font-[family-name:var(--font-display)] text-xl font-semibold">
        Parent download links
      </h2>
      <p className="mt-1 max-w-2xl text-sm text-[var(--color-ink)]/70">
        How long a new link in a parent message stays valid. Links already sent keep the expiry
        they were given.
      </p>
      <div className="mt-4 grid gap-4 md:grid-cols-3">
        {LINK_FIELDS.map((field) => (
          <DayField
            key={field.key}
            label={field.label}
            hint={field.hint}
            value={settings[field.key]}
            disabled={pending}
            onSave={(days) => onPatch({ [field.key]: days })}
          />
        ))}
      </div>
    </section>
  )
}

async function patchSettings(payload: Partial<PlatformSettings>) {
  const { data } = await api.patch<PlatformSettings>('/platform/settings/', payload)
  return data
}

export default function SettingsPage() {
  const queryClient = useQueryClient()
  const settingsQuery = useQuery({
    queryKey: ['platform-settings'],
    queryFn: fetchSettings,
  })

  const mutation = useMutation({
    mutationFn: patchSettings,
    onSuccess: () => {
      toast.success('Settings saved')
      void queryClient.invalidateQueries({ queryKey: ['platform-settings'] })
    },
    onError: (error) => toast.error(errorMessage(error)),
  })

  const settings = settingsQuery.data

  return (
    <div>
      <h1 className="font-[family-name:var(--font-display)] text-3xl font-semibold">
        Platform settings
      </h1>
      <p className="mt-2 max-w-2xl text-sm text-[var(--color-ink)]/70">
        Super admins set public registration, billing grace, parent download links, and which
        channels carry login codes and staff notifications.
      </p>

      {settingsQuery.isLoading && <p className="mt-6 text-sm">Loading…</p>}
      {settings && (
        <div className="mt-6 space-y-4">
          <ChannelSettings
            settings={settings}
            pending={mutation.isPending}
            onPatch={(payload) => mutation.mutate(payload)}
          />
          <ParentLinkSettings
            settings={settings}
            pending={mutation.isPending}
            onPatch={(payload) => mutation.mutate(payload)}
          />
          <div className="space-y-4 rounded-2xl border border-[var(--color-line)] bg-white/90 p-5">
          <h2 className="font-[family-name:var(--font-display)] text-xl font-semibold">
            Registration and billing
          </h2>
          <label className="flex items-center justify-between gap-4 text-sm">
            <span>
              <span className="block font-medium">Public school registration</span>
              <span className="text-[var(--color-ink)]/60">
                When off, `/accounts/signup/` is blocked.
              </span>
            </span>
            <input
              type="checkbox"
              checked={settings.public_school_registration_enabled}
              onChange={(e) =>
                mutation.mutate({
                  public_school_registration_enabled: e.target.checked,
                })
              }
            />
          </label>
          <label className="block text-sm">
            <span className="mb-1 block font-medium">Subscription grace days</span>
            <input
              type="number"
              min={0}
              defaultValue={settings.subscription_grace_days}
              onBlur={(e) => {
                const value = Number(e.target.value)
                if (!Number.isNaN(value) && value !== settings.subscription_grace_days) {
                  mutation.mutate({ subscription_grace_days: value })
                }
              }}
              className="w-40 rounded-xl border border-[var(--color-line)] bg-[var(--color-panel)] px-3 py-2"
            />
          </label>
          </div>
        </div>
      )}
    </div>
  )
}
