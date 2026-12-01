import { useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import { SelectField } from '@/components/ui'
import { clampParentChannel, parentChannelOptions } from './channels'
import { SCHOOL_SETTINGS_QUERY_KEY, getSchoolSettings } from './services'

type NotifyChannelSelectProps = {
  value: string
  onChange: (value: string) => void
  onBlur?: () => void
  error?: string
}

const NotifyChannelSelect = ({ value, onChange, onBlur, error }: NotifyChannelSelectProps) => {
  const { data } = useQuery({
    queryKey: [SCHOOL_SETTINGS_QUERY_KEY],
    queryFn: getSchoolSettings,
  })
  const ready = Boolean(data)
  const sms = data?.sms_enabled ?? true
  const email = data?.email_enabled ?? true
  const options = parentChannelOptions(sms, email)
  const shown = options.some((option) => option.value === value)
    ? value
    : clampParentChannel(value, sms, email)

  useEffect(() => {
    if (!ready || value === shown) return
    onChange(shown)
  }, [ready, value, shown, onChange])

  return (
    <SelectField
      options={options}
      value={shown}
      onChange={onChange}
      onBlur={onBlur}
      error={error}
    />
  )
}

export default NotifyChannelSelect
