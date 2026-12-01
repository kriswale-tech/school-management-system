export type MessagingChannel = 'sms' | 'email' | 'both' | 'off'

export function schoolChannelOptions(sms: boolean, email: boolean) {
  const options: { value: 'sms' | 'email' | 'both'; label: string }[] = []
  if (sms && email) options.push({ value: 'both', label: 'SMS and email' })
  if (sms) options.push({ value: 'sms', label: 'SMS only' })
  if (email) options.push({ value: 'email', label: 'Email only' })
  return options
}

export function parentChannelOptions(sms: boolean, email: boolean) {
  const options: { value: MessagingChannel; label: string }[] = []
  if (sms && email) options.push({ value: 'both', label: 'SMS and email' })
  if (sms) options.push({ value: 'sms', label: 'SMS only' })
  if (email) options.push({ value: 'email', label: 'Email only' })
  options.push({ value: 'off', label: 'Do not notify' })
  return options
}

/** What the school can still send. "Both" follows whichever side the platform has on. */
export function clampSchoolChannel(
  value: string,
  sms: boolean,
  email: boolean,
): 'sms' | 'email' | 'both' {
  if (!sms && !email) {
    if (value === 'sms' || value === 'email' || value === 'both') return value
    return 'both'
  }
  const wantSms = (value === 'sms' || value === 'both') && sms
  const wantEmail = (value === 'email' || value === 'both') && email
  if (wantSms && wantEmail) return 'both'
  if (wantSms) return 'sms'
  if (wantEmail) return 'email'
  return email ? 'email' : 'sms'
}

/** A guardian set to a channel that is off is kept as "do not notify" in the form. */
export function clampParentChannel(value: string, sms: boolean, email: boolean): MessagingChannel {
  if (value === 'off') return 'off'
  if (!sms && !email) return value === 'both' ? 'both' : 'off'
  const wantSms = (value === 'sms' || value === 'both') && sms
  const wantEmail = (value === 'email' || value === 'both') && email
  if (wantSms && wantEmail) return 'both'
  if (wantSms) return 'sms'
  if (wantEmail) return 'email'
  return 'off'
}
